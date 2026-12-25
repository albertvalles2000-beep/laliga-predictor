"""Genera un panel HTML autocontenido con predicciones, rendimiento y aprendizaje."""
from __future__ import annotations

import html
import json
import re
import sys as _sys
import unicodedata

import numpy as np
import pandas as pd

from . import b365, config, db, engine, evaluate, jugadores, nombres, recap
from . import diferido   # fichas y jornadas ocultas como texto, para que el panel se abra antes (22/12/2026)
from . import columnas   # Jornada en ordenador: las dos columnas acaban a la par (23/12/2026)
from . import penaltis as _pn   # lanzadores de penaltis (W4, 18/12/2026)
from . import quien_tira as _qt   # «Quién los tira» en Todos los mercados (19/12/2026)
from . import en_juego as _ej   # «En juego hoy» (c8, 18/12/2026)
from . import jornada_extra as _je   # el duelo, el derbi, las previsiones de la jornada y las designaciones arbitrales (20/12/2026)
from . import arbitro as _arb   # ficha del árbitro (c5, 18/12/2026)
from . import fichas_extra as _fx   # bloques nuevos de las fichas (bocetos aprobados el 10/12/2026)
from . import partido_campo as _pcm   # «El partido»: los onces en el campo, las cifras y el reloj en un solo bloque (21/12/2026)
from . import markets as mk
from . import afavor as _af   # «A favor y en contra» (A y B, 19/12/2026)
from . import mercados_ui as _mkui   # «Todos los mercados» de la ficha: buscador, etiquetas y filas (G+H, 19/12/2026)
from . import porque as _pq   # el porqué de cada apuesta, 19/12/2026
from . import como_juega as _cj   # «Cómo juega cada uno» C: dos bloques y un selector común (21/12/2026)
from . import temporada_extra as _tx
from . import web as _web   # modo web (LAB_WEB=1): enlaces, interno aparte y almacén propio
from . import crests as _crx
from .tema import pleg as _pleg   # lo secundario, plegado (20/12/2026)
from .tema import cid_de as _tema_cid   # escudo del rival en el globo (19/12/2026)
from .tema import fm_i as _tema_fm   # cuadrito de la racha con su globo (18/12/2026)

DAYS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
MONTHS = ["", "ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
_MESES_L = ["", "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
MARKET_NAMES = {"1X2": "Resultado 1X2", "OU25": "Más/menos 2,5 goles", "BTTS": "Ambos marcan",
                "OU15": "Más/menos 1,5", "OU35": "Más/menos 3,5", "CORNERS95": "Córners ±9,5",
                "CARDS45": "Tarjetas ±4,5"}
MODEL_NAMES = {"blend": "Modelo final", "dc": "Dixon-Coles", "ml": "Machine learning", "mercado": "Mercado (cuotas)"}

e = html.escape


def num(n) -> str:
    return f"{int(n):,}".replace(",", ".")


def pct(x, d=0):
    return "–" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{100 * x:.{d}f}%"


def pct3(p) -> tuple[int, int, int]:
    """Los tres porcentajes del 1X2 en enteros que suman 100 (método del resto mayor), en toda la web igual."""
    v = [max(0.0, float(x)) for x in list(p)[:3]]
    t = sum(v) or 1.0
    raw = [100 * x / t for x in v]
    base = [int(x) for x in raw]
    for i in sorted(range(3), key=lambda i: raw[i] - base[i], reverse=True)[:100 - sum(base)]:
        base[i] += 1
    return tuple(base)


# Las probabilidades se quedan por dentro (miden si lo que decimos se cumple); en el panel se dicen con palabras.
NIVELES = ((0.85, "casi seguro"), (0.70, "muy probable"), (0.55, "probable"), (0.45, "igualado"),
           (0.30, "poco probable"), (0.15, "improbable"), (0.0, "muy improbable"))


def nivel_p(p, mayus: bool = True) -> str:
    """Ya no se dice con palabras lo probable de una apuesta: todo lo que se recomienda es probable. Devuelve vacío."""
    return ""


def _nivel_p_palabras(p, mayus: bool = True) -> str:
    if p is None or p != p:
        return "–"
    t = next(t for lim, t in NIVELES if p >= lim)
    return t[:1].upper() + t[1:] if mayus else t


def fav_txt(p, home: str, away: str) -> str:
    """El 1 X 2 dicho con palabras: «Favorito claro: Atlético», «Ligero favorito: …», «Muy igualado»."""
    if not p or any(v != v for v in p):
        return ""
    k = int(np.argmax(p))
    top = p[k]
    if k == 1:
        return "Lo más probable es el empate" if top >= 0.36 else "Muy igualado"
    quien = nombres.corto(home if k == 0 else away)
    if top >= 0.65:
        return f"Favorito claro: {quien}"
    if top >= 0.50:
        return f"Favorito: {quien}"
    if top >= 0.40:
        return f"Ligero favorito: {quien}"
    return "Muy igualado"


def nivel_corto(p) -> str:
    """Para celdas de tabla (simulación de la temporada): una palabra corta en vez del porcentaje."""
    if p is None or p != p or p < 0.005:
        return "–"
    for u, t in ((0.9, "casi seguro"), (0.65, "alta"), (0.4, "media"), (0.15, "baja"), (0.0, "remota")):
        if p >= u:
            return t
    return "–"


def fuerza(p) -> int:
    """Intensidad del favorito para pintar (3 claro, 2 favorito, 1 ligero)."""
    m = max(p) if p else 0
    return 3 if m >= 0.65 else (2 if m >= 0.50 else 1)


def fdate(d: pd.Timestamp) -> str:
    return f"{DAYS[d.weekday()]} {d.day} {MONTHS[d.month]}"


CSS = """
/* Layout: barra azul marino fija (marca, apartados, competición); en Jornada, columna de partidos + clasificación
   a la derecha. Estilo de diario deportivo: tonos fríos, Roboto, esquinas rectas, escudos oficiales. Un solo tema claro. */
:root {
  --bg: #eef1f4; --surface: #ffffff; --surface-2: #f6f8fa; --fg: #14202b; --muted: #6b7783; --line: #dbe1e7; --line-2: #c7d0d9;
  --navy: #12263a; --navy-2: #1b3550; --navy-ink: #a9b8c8; --sky: #8cc4f5;
  --accent: #2f6fbf; --accent-ink: #ffffff; --home: #2563b8; --draw: #6b7783; --away: #7c3aed;
  --good: #2e7d4f; --bad: #c0392b; --warn: #b7791f; --pitch: #2f7a4b; --pitch-2: #358553; --pitch-line: rgba(255,255,255,.6);
  --r: 0px; --bar-ink: #ffffff;
  --display: "Roboto Condensed", "Arial Narrow", sans-serif;
  --brand: "Bebas Neue", "Anton", "Roboto Condensed", sans-serif;   /* solo el nombre «Al Segundo Palo» (antes «El Laboratorio»; 17/12/2026) */
  --body: "Roboto", Arial, sans-serif;
  --mono: "Roboto Condensed", "Arial Narrow", sans-serif;
  color-scheme: light;
}
* { box-sizing: border-box; }
[hidden] { display: none !important; }
body { background: var(--bg); color: var(--fg); font-family: var(--body); font-size: 15px; line-height: 1.5; }
.wrap { max-width: 1120px; margin: 0 auto; padding-block: 32px 64px;
  padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px));
  display: grid; gap: 48px; }
header { display: grid; gap: 10px; }
.eyebrow { font-family: var(--mono); font-size: 12px; letter-spacing: .08em; text-transform: uppercase; color: var(--muted); }
h1 { font-family: var(--display); font-weight: 700; font-size: clamp(36px, 6vw, 56px); line-height: 1; margin: 0;
  letter-spacing: .01em; text-wrap: balance; }
h2 { font-family: var(--display); font-weight: 600; font-size: 28px; margin: 0; letter-spacing: .01em; }
.lede { color: var(--muted); max-width: 68ch; margin: 0; }
.chips { display: flex; flex-wrap: wrap; gap: 8px; }
.chip { font-family: var(--mono); font-size: 12px; padding: 4px 10px; border-radius: 999px; border: 1px solid var(--line);
  background: var(--surface); }
.chip.warn { border-color: var(--warn); color: var(--warn); }
section { display: grid; gap: 16px; min-width: 0; }
.sec-head { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 8px; }
.sec-head p { margin: 0; color: var(--muted); font-size: 14px; max-width: 70ch; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 14px; }
.match { background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 16px; display: grid; gap: 12px; min-width: 0; }
.mhead { display: flex; flex-wrap: wrap; gap: 4px 12px; justify-content: space-between; font-family: var(--mono); font-size: 12px; color: var(--muted); }
.teams { display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; gap: 8px; }
.teams .t { font-family: var(--display); font-size: 22px; font-weight: 600; line-height: 1.1; }
.teams .t.away { text-align: right; }
.xg { font-family: var(--mono); font-size: 13px; color: var(--muted); text-align: center; white-space: nowrap; }
.bar { display: flex; height: 30px; border-radius: 6px; overflow: hidden; font-family: var(--mono); font-size: 12px; font-weight: 600; }
.bar span { display: flex; align-items: center; justify-content: center; color: #fff; min-width: 0; overflow: hidden; white-space: nowrap; }
.bar .h { background: var(--home); } .bar .d { background: var(--draw); } .bar .a { background: var(--away); }
.bar span.nolab { font-size: 0; }
.legend { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-top: -2px; }
.legend div { display: grid; gap: 1px; border-left: 4px solid var(--c); padding-left: 8px; min-width: 0; }
.legend div:nth-child(2) { justify-self: center; } .legend div:last-child { justify-self: end; text-align: right; border-left: 0; border-right: 4px solid var(--c); padding: 0 8px 0 0; }
.legend b { font-family: var(--display); font-size: 26px; font-weight: 700; line-height: 1; font-variant-numeric: tabular-nums; }
.legend small { font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: .05em; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.kv { display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; }
.kv div { display: grid; gap: 2px; }
.kv dt { font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: .05em; }
.kv dd { margin: 0; font-family: var(--display); font-weight: 600; font-size: 22px; line-height: 1.1; font-variant-numeric: tabular-nums; }
.kv { border-top: 1px solid var(--line); padding-top: 10px; }
.scores { font-size: 13px; color: var(--muted); }
.scores b { font-family: var(--mono); color: var(--fg); font-weight: 600; }
.tbl-wrap { overflow-x: auto; background: var(--surface); border: 1px solid var(--line); border-radius: 10px; }
table { border-collapse: collapse; width: 100%; font-size: 14px; }
th, td { padding: 9px 12px; text-align: right; border-bottom: 1px solid var(--line); white-space: nowrap; }
th:first-child, td:first-child, th.l, td.l { text-align: left; }
th { font-size: 11px; text-transform: uppercase; letter-spacing: .06em; color: var(--muted); font-weight: 600; }
td { font-family: var(--mono); font-variant-numeric: tabular-nums; }
td.l, td:first-child { font-family: var(--body); }
tr:last-child td { border-bottom: 0; }
.best { color: var(--good); font-weight: 700; }
.two { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 14px; }
.panel { background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 16px; display: grid; gap: 10px; min-width: 0; }
.panel h3 { margin: 0; font-size: 15px; }
.panel p { margin: 0; color: var(--muted); font-size: 13px; }
svg text { fill: var(--muted); font-family: var(--mono); font-size: 11px; }
.meter { height: 8px; background: var(--line); border-radius: 4px; overflow: hidden; }
.meter i { display: block; height: 100%; background: var(--accent); }
.wrow { display: grid; grid-template-columns: 150px 1fr 90px; gap: 10px; align-items: center; font-size: 13px; }
.wrow span:last-child { font-family: var(--mono); text-align: right; }
.prob { display: inline-block; min-width: 52px; }
.cellbar { position: relative; }
.cellbar i { position: absolute; left: 0; top: 20%; bottom: 20%; background: var(--accent); opacity: .18; border-radius: 3px; }
footer { color: var(--muted); font-size: 13px; display: grid; gap: 6px; max-width: 75ch; }

.picks { display: grid; gap: 6px; }
.pick { display: grid; grid-template-columns: 1fr auto auto; gap: 10px; align-items: baseline; font-size: 13px;
  padding: 6px 0; border-top: 1px solid var(--line); }
.pick .sel { min-width: 0; }
.pick .mine { grid-column: 1 / -1; }
.pick .num { font-family: var(--mono); font-variant-numeric: tabular-nums; white-space: nowrap; }
.pick .odds { font-family: var(--mono); color: var(--muted); white-space: nowrap; font-size: 12px; }
.tag { font-family: var(--mono); font-size: 11px; padding: 1px 6px; border-radius: 4px; border: 1px solid var(--line); color: var(--muted); }
.tag.real { border-color: var(--home); color: var(--home); }
details { border-top: 1px solid var(--line); padding-top: 8px; }
summary { cursor: pointer; font-size: 13px; color: var(--accent); font-weight: 600; }
summary:focus-visible, a:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.mk-group { margin-top: 10px; }
.mk-group h4 { margin: 0 0 4px; font-size: 11px; text-transform: uppercase; letter-spacing: .06em; color: var(--muted); }
.mk-row { display: grid; grid-template-columns: minmax(120px, 1fr) 2fr; gap: 8px; font-size: 12px; padding: 3px 0; }
.mk-row .opts { display: flex; flex-wrap: wrap; gap: 4px 10px; font-family: var(--mono); }
.mk-row .opts b { font-weight: 600; }
.mk-row .opts span.hi { color: var(--home); }
.combo { background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 16px; display: grid; gap: 8px; min-width: 0; }
.combo-head { display: flex; justify-content: space-between; align-items: baseline; gap: 10px; flex-wrap: wrap; }
.combo-head .big { font-family: var(--display); font-size: 34px; font-weight: 700; line-height: 1; }
.combo-head .sub { font-family: var(--mono); font-size: 13px; color: var(--muted); }
.leg { font-size: 13px; display: grid; grid-template-columns: 1fr auto; gap: 8px; border-top: 1px solid var(--line); padding-top: 6px; }
.leg small { display: block; color: var(--muted); }
.leg .num { display: inline-flex; align-items: center; gap: 6px; }
.leg-x { border: 0; background: transparent; color: var(--muted); cursor: pointer; font-size: 12px; line-height: 1;
  width: 24px; height: 24px; border-radius: 50%; }
.leg-x:hover, .leg-x:focus-visible { background: var(--line); color: var(--bad); }
.cb-ctl { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; border-top: 1px solid var(--line); padding-top: 8px; }
.cb-ctl button { font: 600 12px var(--body); border: 1px solid var(--line); background: var(--surface); color: var(--fg);
  border-radius: 8px; padding: 6px 10px; cursor: pointer; min-height: 32px; }
.cb-ctl button:hover { border-color: var(--accent); color: var(--accent); }
.cb-msg { font-size: 12px; color: var(--muted); }
.mine { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; border-top: 1px dashed var(--line); padding-top: 8px; font-size: 13px; }
.mine label { display: flex; align-items: center; gap: 6px; color: var(--muted); }
.mine input { width: 70px; font: 600 14px var(--mono); padding: 5px 7px; border: 1px solid var(--line); border-radius: 6px;
  background: var(--bg); color: var(--fg); }
.mine input:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
.mine output { font-weight: 600; }
.mine.good output { color: var(--good); } .mine.bad output { color: var(--bad); } .mine.even output { color: var(--muted); }
.bank { display: flex; flex-wrap: wrap; gap: 8px 16px; align-items: center; }
.bank input { width: 120px; font: 600 16px var(--mono); padding: 8px 10px; border: 1px solid var(--line); border-radius: 8px; background: var(--bg); color: var(--fg); }
.mine.compact { border: 0; padding: 0; gap: 4px 6px; font-size: 12px; justify-content: flex-end; }
.mine.compact input { width: 54px; font-size: 12px; padding: 3px 5px; }
.cb-ex { display: flex; flex-wrap: wrap; gap: 6px; }
.cb-ex button { font: 12px var(--body); border: 1px dashed var(--line); background: transparent; color: var(--muted); border-radius: 999px;
  padding: 3px 9px; cursor: pointer; text-decoration: line-through; }
.res-win { color: var(--good); font-weight: 700; } .res-lose { color: var(--bad); font-weight: 700; } .res-void { color: var(--muted); }
.stat-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; }
.stat { background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 14px; display: grid; gap: 2px; }
.stat .v { font-family: var(--display); font-size: 30px; font-weight: 700; line-height: 1.1; font-variant-numeric: tabular-nums; }
.stat .l { font-size: 12px; color: var(--muted); }
.note { font-size: 13px; color: var(--muted); max-width: 75ch; margin: 0; }

.pp { display: grid; gap: 4px; }
.pp[hidden], section[hidden] { display: none !important; }
.pp-btn { font: 600 13px var(--body); color: var(--surface); background: var(--accent); border: 0; border-radius: 8px;
  padding: 9px 12px; cursor: pointer; text-align: center; }
.pp-btn:hover { filter: brightness(1.08); }
.pp-btn:focus-visible { outline: 2px solid var(--fg); outline-offset: 2px; }
.pp-btn:disabled { opacity: .6; cursor: default; }
.pp-msg { font-size: 12px; color: var(--muted); }
.pp-btn.again { background: transparent; color: var(--accent); border: 1px solid var(--accent); }
.pp-state { display: flex; align-items: center; gap: 8px; font-size: 13px; color: var(--fg); }
.pp-state::before { content: ""; width: 8px; height: 8px; border-radius: 50%; background: var(--draw); flex: none; }
.pp-state.ok::before { background: var(--good); }
.gen { display: grid; gap: 10px; border-top: 1px solid var(--line); padding-top: 12px; }
.gen-ctl { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.gen-ctl button { font: 600 13px var(--body); border: 1px solid var(--line); background: var(--surface); color: var(--fg);
  border-radius: 8px; padding: 8px 12px; cursor: pointer; min-height: 38px; }
.gen-ctl button:hover { border-color: var(--accent); color: var(--accent); }
.gen-ctl button:disabled { opacity: .4; cursor: default; color: var(--fg); border-color: var(--line); }
.gen-ctl label { display: flex; align-items: center; gap: 6px; font-size: 13px; color: var(--muted); }
.gen-ctl input { width: 76px; font: 600 15px var(--mono); padding: 7px 8px; border: 1px solid var(--line); border-radius: 8px;
  background: var(--bg); color: var(--fg); }
.gen-meter { height: 6px; border-radius: 3px; background: linear-gradient(90deg, var(--good), var(--draw), var(--away)); position: relative; }
.gen-meter i { position: absolute; top: -4px; width: 4px; height: 14px; border-radius: 2px; background: var(--fg); transform: translateX(-2px); }
.pp-msg.ok { color: var(--good); } .pp-msg.err { color: var(--bad); }

.ctx { list-style: none; margin: 0; padding: 0; display: grid; gap: 3px; font-size: 12px; color: var(--muted); }
.ctx b { color: var(--fg); font-weight: 600; }
.news { list-style: none; margin: 0; padding: 0; display: grid; gap: 5px; font-size: 12px; }
.nd { color: var(--muted); font-family: var(--mono); font-size: 11px; }
.tag.sig { border-color: var(--warn); color: var(--warn); }

.an-h { margin: 10px 0 4px; font-size: 12px; text-transform: uppercase; letter-spacing: .06em; color: var(--muted); }
.an-p { margin: 0 0 6px; font-size: 13px; line-height: 1.55; }
.an-ul { margin: 0 0 6px; padding-left: 18px; font-size: 13px; display: grid; gap: 4px; }
text.pl { font-size: 12px; fill: var(--fg); font-family: var(--body); font-weight: 600; paint-order: stroke; stroke: var(--pitch); stroke-width: 3px; }
.pf { font-size: 12px; font-family: var(--mono); font-weight: 600; }
.pitch { max-width: 420px; display: block; margin: 0 auto; }
.stys { display: grid; gap: 4px; font-size: 12px; }
.sty { display: grid; grid-template-columns: 44px 1fr 92px 1fr 44px; gap: 6px; align-items: center; }
.sty.head { font-size: 11px; color: var(--muted); }
.sty.head span:first-child { color: var(--fg); font-weight: 600; } .sty.head span:last-child { color: var(--fg); font-weight: 600; text-align: right; }
.sv { font-family: var(--mono); font-variant-numeric: tabular-nums; } .sv.a { text-align: right; }
.sl { text-align: center; color: var(--muted); }
.sb { height: 7px; background: var(--line); border-radius: 4px; overflow: hidden; display: flex; }
.sty .sb:nth-of-type(2) { justify-content: flex-end; }
.sb i { display: block; height: 100%; } .sb i.h { background: var(--home); } .sb i.a { background: var(--away); }
.pcols { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; }
.plist { list-style: none; margin: 0; padding: 0; display: grid; gap: 4px; font-size: 12px; }
.plist li { display: flex; justify-content: space-between; gap: 6px; border-top: 1px solid var(--line); padding-top: 3px; }

.mlist { display: grid; gap: 6px; }
.day { margin: 12px 0 2px; font-size: 12px; text-transform: uppercase; letter-spacing: .08em; color: var(--muted); font-weight: 600; }
.mrow { display: grid; grid-template-columns: 56px minmax(150px, 1.2fr) minmax(180px, 1.4fr) minmax(200px, 1.6fr) 18px; gap: 14px;
  align-items: center; padding: 12px 14px; background: var(--surface); border: 1px solid var(--line); border-radius: 10px;
  color: var(--fg); text-decoration: none; }
.mrow:hover { border-color: var(--accent); }
.mrow:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.mt { font-family: var(--mono); font-size: 14px; display: grid; } .mt small { color: var(--muted); font-size: 11px; }
.mteams { display: grid; gap: 2px; font-family: var(--display); font-size: 19px; line-height: 1.1; min-width: 0; }
.mteams b { font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.mbar { display: grid; gap: 4px; min-width: 0; } .mbar small { color: var(--muted); font-size: 11px; }
.bar.mini { height: 20px; font-size: 10.5px; }
.mpick { display: grid; gap: 5px; font-size: 12.5px; min-width: 0; }
.mpick .rk { font-size: 10.5px; text-transform: uppercase; letter-spacing: .06em; color: var(--muted); margin-right: 4px; }
.mchips { display: flex; flex-wrap: wrap; gap: 4px; }
.mchips .chip { font-size: 10.5px; padding: 1px 7px; }
.chip.ok { border-color: var(--good); color: var(--good); }
.mgo { font-family: var(--display); font-size: 26px; color: var(--muted); }
.detail { display: grid; gap: 14px; }
.back { font-size: 14px; color: var(--accent); font-weight: 600; text-decoration: none; justify-self: start; }
.back:hover { text-decoration: underline; }
.dhead { display: grid; gap: 4px; }
.dtitle { font-family: var(--display); font-size: clamp(30px, 5vw, 44px); margin: 0; line-height: 1.05; }
.dtitle .vs { color: var(--muted); font-size: .6em; }
.dgrid { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.15fr); gap: 14px; align-items: start; }
.dcol { display: grid; gap: 14px; min-width: 0; }
.detail .panel h3 { font-size: 13px; text-transform: uppercase; letter-spacing: .06em; color: var(--muted); margin: 0; }
details.panel > summary { font-size: 14px; }
@media (max-width: 860px) {
  .mrow { grid-template-columns: 48px 1fr 18px; grid-template-areas: "t teams go" "bar bar bar" "pick pick pick"; gap: 8px 12px; }
  .mt { grid-area: t; } .mteams { grid-area: teams; } .mbar { grid-area: bar; } .mpick { grid-area: pick; } .mgo { grid-area: go; }
  .dgrid { grid-template-columns: 1fr; }
}

.sgp { display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 10px; }

.lineup { display: grid; grid-template-columns: minmax(0, 420px) minmax(0, 1fr); gap: 18px; align-items: start; }
@media (max-width: 860px) { .lineup { grid-template-columns: 1fr; } }

.duel { border-top: 1px solid var(--line); padding: 8px 0; display: grid; gap: 4px; font-size: 13px; }
.duel-h { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; justify-content: space-between; }
.duel-b { display: grid; grid-template-columns: 1fr auto 1fr; gap: 8px; align-items: center; }
.duel-b ul { list-style: none; margin: 0; padding: 0; display: grid; gap: 2px; min-width: 0; }
.duel-vs { font-family: var(--display); color: var(--muted); font-size: 15px; }
.lineup > div { min-width: 0; }

.chips.small .chip { font-size: 11px; padding: 2px 8px; }
.mrow.done { opacity: .95; }
.mscore { font-family: var(--display); font-size: 26px; font-weight: 700; }
.up { color: var(--good); font-weight: 600; } .down { color: var(--bad); font-weight: 600; }
.chart { margin: 0; background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 14px; display: grid; gap: 8px; }
.chart figcaption { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 6px 12px; font-size: 13px; }
.chart .lg { display: flex; flex-wrap: wrap; gap: 4px 12px; align-items: center; color: var(--muted); font-size: 12px; }
.chart .lg i { display: inline-block; width: 16px; height: 0; border-top: 2px solid var(--accent); margin-right: -6px; }
.chart .lg i.s2 { border-top: 2px dashed var(--muted); }
.chart .lg i.s3 { width: 10px; height: 10px; border: 2px solid var(--accent); border-radius: 50%; background: var(--surface); }
.chart svg { width: 100%; height: auto; display: block; max-height: 300px; }
.chart .ch-narrow { display: none; }
@media (max-width: 600px) { .chart .ch-wide { display: none; } .chart .ch-narrow { display: block; } }
.panel { align-content: start; }
.errs { grid-template-columns: minmax(0, 1fr); }
.errs .news li { overflow-wrap: anywhere; }
.errs table { font-size: 12px; min-width: 0; width: 100%; }
.errs th, .errs td { padding: 6px 5px; white-space: normal; }
.chart .g { stroke: var(--line); stroke-width: 1; }
.chart .ref { stroke: var(--muted); stroke-width: 2; stroke-dasharray: 5 4; }
.chart .ln { fill: none; stroke: var(--accent); stroke-width: 2; stroke-linejoin: round; }
.chart .sm { fill: var(--accent); stroke: var(--surface); stroke-width: 2; }
.chart .lv { fill: var(--surface); stroke: var(--accent); stroke-width: 3; }
.chart .hit { fill: transparent; }
.chart .pt:hover .sm, .chart .pt:hover .lv { r: 7; }
.lg-switch { display: inline-flex; gap: 4px; padding: 4px; border: 1px solid var(--line); border-radius: 999px;
  background: var(--surface); width: fit-content; }
.lg-switch a, .lg-switch span { font: 600 13px var(--body); padding: 6px 16px; border-radius: 999px; text-decoration: none; min-height: 32px;
  display: inline-flex; align-items: center; }
.lg-switch .lg-on { background: var(--accent); color: var(--surface); }
.lg-switch .lg-off { color: var(--fg); }
.lg-switch .lg-off:hover { background: var(--bg); }
.fgrid { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 12px; }
.flist { list-style: none; margin: 0; padding: 0; display: grid; gap: 4px; font-size: 13px; }
.flist li { display: grid; grid-template-columns: 24px 64px 1fr auto; gap: 8px; align-items: center; }
.flist.h2h li { grid-template-columns: 64px 1fr auto; }
.flist .fd { font-family: var(--mono); font-size: 12px; color: var(--muted); }
.flist .fo { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.flist .fs { font-family: var(--mono); font-weight: 600; }
.fr { width: 22px; height: 22px; border-radius: 5px; display: grid; place-items: center; font: 700 11px var(--mono); color: var(--surface); }
.fr-G { background: var(--good); } .fr-E { background: var(--draw); } .fr-P { background: var(--bad); }
.qtab td.qs { background: color-mix(in srgb, var(--good) 22%, transparent); font-weight: 700; }
.chip.small { font-size: 10px; padding: 1px 6px; }
.jnav { display: flex; gap: 8px; align-items: center; }
.jnav button { font: 700 18px var(--body); width: 44px; height: 44px; border-radius: 10px; border: 1px solid var(--line);
  background: var(--surface); color: var(--fg); cursor: pointer; }
.jnav button:disabled { opacity: .35; cursor: default; }
.jnav select { font: 600 15px var(--body); height: 44px; padding: 0 12px; border-radius: 10px; border: 1px solid var(--line);
  background: var(--surface); color: var(--fg); }
.jd { display: grid; gap: 12px; }
.jd[hidden] { display: none !important; }
.arch-ctl { display: flex; flex-wrap: wrap; gap: 8px; }
.arch-ctl input { flex: 1 1 240px; font: 15px var(--body); padding: 10px 12px; border: 1px solid var(--line); border-radius: 8px;
  background: var(--surface); color: var(--fg); min-height: 44px; }
.arch-ctl select { font: 14px var(--body); padding: 8px 10px; border: 1px solid var(--line); border-radius: 8px; background: var(--surface); color: var(--fg); min-height: 44px; }
.arch-ctl input:focus-visible, .arch-ctl select:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
.verdict { font-size: 14px; padding: 8px 12px; border-radius: 8px; background: var(--bg); border-left: 4px solid var(--draw); color: var(--fg) !important; }
.verdict.v2 { border-color: var(--good); } .verdict.v0 { border-color: var(--bad); }
.reading { list-style: none; margin: 0; padding: 0; display: grid; gap: 8px; }
.reading li { display: grid; grid-template-columns: 26px 1fr; gap: 8px; align-items: start; font-size: 13px; }
.reading li p { margin: 2px 0 0; color: var(--muted); }
.reading .ri { width: 24px; height: 24px; border-radius: 50%; display: grid; place-items: center; font-weight: 700; font-size: 13px;
  background: var(--line); }
.reading .v2 .ri { background: var(--good); color: var(--surface); } .reading .v0 .ri { background: var(--bad); color: var(--surface); }
.reading .v1 .ri { background: var(--draw); color: var(--surface); }
.stat-row.mini .stat { padding: 10px; } .stat-row.mini .v { font-size: 24px; }
.pf { display: flex; flex-wrap: wrap; gap: 6px; }
.pf button { font: 600 12px var(--body); border: 1px solid var(--line); background: var(--surface); color: var(--fg); border-radius: 999px;
  padding: 6px 12px; cursor: pointer; min-height: 32px; }
.pf button[aria-pressed="true"] { background: var(--accent); border-color: var(--accent); color: var(--surface); }
.pl details, .pql details { border-top: 1px solid var(--line); padding: 6px 0; }
.pql summary { cursor: pointer; font-size: 13px; font-weight: 600; }
.pql .news { margin-top: 6px; }
.arq { display: grid; grid-template-columns: 18px 1fr; gap: 6px; align-items: start; }
.pl summary { cursor: pointer; font-size: 13px; font-weight: 600; }
.pl .news { margin-top: 6px; }
.arch-embed { display: grid; gap: 16px; }
@media (max-width: 860px) { .mrow.done { grid-template-areas: "t teams go" "bar bar bar" "pick pick pick"; } .mscore { grid-area: bar; } }
@media (max-width: 480px) { .kv { grid-template-columns: repeat(2, 1fr); } .wrow { grid-template-columns: 110px 1fr 70px; } }

/* ---------- estilo diario deportivo (sobrescribe lo anterior) ---------- */
* { border-radius: 0 !important; }
body { margin: 0; font: 14px/1.45 var(--body); background: var(--bg); color: var(--fg); }
body::before { content: ""; position: fixed; inset: 0 0 auto; height: env(safe-area-inset-top, 0px); z-index: 30; background: var(--navy); }
.appbar { display: block; position: sticky; top: env(safe-area-inset-top, 0px); z-index: 20; background: var(--navy); color: #fff; }
.appbar-in { max-width: 1200px; margin: 0 auto; display: flex; align-items: stretch; gap: 22px; min-height: 52px;
  padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); }
.brand { display: flex; align-items: center; font: 700 17px var(--brand); text-transform: uppercase; letter-spacing: .01em; color: #fff; text-decoration: none; white-space: nowrap; }
.brand span { color: var(--sky); margin-left: 5px; }
.brand-i { width: 25px; height: 22px; margin-right: 9px; color: var(--sky); flex: none; }
.tabs { display: flex; overflow-x: auto; scrollbar-width: none; }
.tabs::-webkit-scrollbar { display: none; }
.tabs a { display: flex; align-items: center; padding: 0 13px; font: 500 14px var(--display); text-transform: uppercase; color: var(--navy-ink);
  text-decoration: none; border-bottom: 3px solid transparent; white-space: nowrap; }
.tabs a:hover { color: #fff; }
.tabs a[aria-current="page"] { color: #fff; background: var(--navy-2); border-bottom-color: var(--accent); }
.lg-switch { margin-left: auto; display: flex; align-items: center; gap: 0; padding: 0; border: 0; background: transparent; }
.lg-switch a, .lg-switch span { padding: 6px 12px; font: 500 13px var(--display); text-transform: uppercase; color: var(--navy-ink);
  border: 1px solid #2c4763; text-decoration: none; min-height: 0; }
.lg-switch > * + * { border-left: 0; }
.lg-switch .lg-on { background: #fff; color: var(--navy); border-color: #fff; box-shadow: none; }
.lg-switch .lg-off { color: var(--navy-ink); }
.lg-switch .lg-off:hover { color: #fff; background: transparent; }
/* cabecera en dos niveles */
.appbar { background: var(--navy); }
.ab-in { max-width: 1200px; margin: 0 auto; display: flex; align-items: stretch; gap: 28px;
  padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); }
.ab-top .ab-in { min-height: 54px; }
.ab-top .brand { font-size: 18px; }
.appbar .lg-switch { margin-left: auto; display: flex; align-items: stretch; gap: 0; overflow-x: auto; scrollbar-width: none; }
.appbar .lg-switch::-webkit-scrollbar { display: none; }
.appbar .lg-switch a, .appbar .lg-switch span { display: flex; align-items: center; padding: 0 14px; border: 0; border-bottom: 3px solid transparent;
  font: 700 13.5px var(--display); text-transform: uppercase; letter-spacing: .04em; white-space: nowrap; color: var(--navy-ink); background: transparent; }
.appbar .lg-switch .lg-on { color: #fff; background: transparent; border-bottom-color: var(--sky); }
.appbar .lg-switch .lg-off:hover { color: #fff; }
.ab-sub { background: #1b3550; border-top: 1px solid rgba(255,255,255,.08); }
.ab-sub .ab-in { min-height: 42px; }
.j5 { min-width: 0; margin: 14px 0; --c: var(--accent); }
.j5 header { display: flex; flex-wrap: wrap; align-items: center; gap: 14px 30px; padding: 14px 18px; background: var(--navy); color: #fff; border-left: 5px solid var(--c); }
.j5-tt { display: grid; gap: 3px; margin-right: auto; } .j5-tt b { font: 700 22px/1 var(--display); text-transform: uppercase; }
.j5-tt span { font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .06em; color: var(--sky); }
.j5-n { display: flex; gap: 24px; } .j5-n span { display: grid; gap: 2px; } .j5-n b { font: 700 32px/1 var(--display); }
.j5-n small, .j5-l { font: 500 11px var(--display); text-transform: uppercase; letter-spacing: .05em; color: #b9c9d9; }
.j5-r { flex: 1 1 260px; max-width: 400px; display: grid; gap: 6px; min-width: 0; }
.j5-b { display: flex; gap: 2px; height: 12px; } .j5-b span { min-width: 4px; } .j5-b span:first-child { border-radius: 4px 0 0 4px; } .j5-b span:last-child { border-radius: 0 4px 4px 0; }
.j5-b .l, .j5-l .l::before { background: #fff; } .j5-b .x, .j5-l .x::before { background: #7f93a8; } .j5-b .v, .j5-l .v::before { background: var(--sky); }
.j5-l { display: flex; flex-wrap: wrap; gap: 3px 14px; } .j5-l span::before { content: ""; display: inline-block; width: 9px; height: 9px; margin-right: 5px; border-radius: 2px; }
.j5-l b { color: #fff; font-size: 13px; margin-left: 3px; }
.j5-s { display: grid; grid-auto-flow: column; grid-auto-columns: minmax(214px, 1fr); gap: 10px; overflow-x: auto; scroll-snap-type: x mandatory; padding: 10px 0 8px; scrollbar-width: thin; }
.j5k { scroll-snap-align: start; display: grid; grid-template-columns: minmax(0, 1fr); align-content: start; gap: 9px; padding: 14px 14px 16px; background: var(--surface); border: 1px solid var(--line); border-top: 3px solid var(--c); min-width: 0;
  transition: transform .16s, box-shadow .16s; }
.j5k:hover { transform: translateY(-3px); box-shadow: 0 10px 22px rgba(11,27,44,.12); }
.j5k-t { display: flex; align-items: center; justify-content: space-between; gap: 8px; min-height: 36px; } .j5k-c { display: flex; align-items: center; gap: 7px; }
.j5k-t em { font: 700 34px/1 var(--display); font-style: normal; color: var(--line-2); }
.j5k > * { min-width: 0; }
.j5k-d { font: 700 42px/1 var(--display); color: var(--navy); display: flex; flex-wrap: wrap; align-items: baseline; min-width: 0; overflow-wrap: anywhere; } .j5k-d i { font-style: normal; margin: 0 4px; color: var(--accent); }
.j5k-d small { margin-left: 7px; font: 700 13px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--muted); }
.j5k p { margin: 0; font: 400 14px/1.45 var(--body); color: var(--fg); }
.j5 > details.pl-dd { margin-top: 10px; } .j5 > details.pl-dd .an-h { margin: 0 0 8px; }   /* P6 (21/12/2026): las tarjetas de cada partido, plegadas bajo el resumen */
.jd > .j5 { margin-bottom: 0; } .jdays > .day:first-child { margin-top: 0 !important; }
.j5-pt { margin-bottom: 14px; }
.j5-old { margin: 4px 0 0; } .j5-old > summary { cursor: pointer; padding: 10px 0; font: 700 14px var(--display); text-transform: uppercase; letter-spacing: .04em; color: var(--accent); }
@media (max-width: 720px) { .j5-s { grid-auto-columns: 78%; } .j5 header { padding: 12px 14px; gap: 12px 22px; } .j5-n b { font-size: 26px; } .j5-r { flex-basis: 100%; max-width: none; } }
@media (prefers-reduced-motion: reduce) { .j5k { transition: none; } .j5k:hover { transform: none; } }
.j5b { background: var(--surface); border: 1px solid var(--line); border-left: 4px solid var(--accent); padding: 14px 16px 6px; margin: 14px 0; }
.j5b h3 { margin: 0; font: 700 19px var(--display); text-transform: uppercase; color: var(--navy); } .j5b-s { margin: 2px 0 8px; font-size: 13px; color: var(--muted); }
.j5b ol { list-style: none; margin: 0; padding: 0; counter-reset: j5; }
.j5b li { counter-increment: j5; display: grid; grid-template-columns: 26px minmax(0, 1fr); gap: 8px; padding: 9px 0; border-top: 1px solid var(--line); font: 400 15px/1.45 var(--body); }
.j5a { margin: 8px 0; padding: 0 16px; } .j5a summary { cursor: pointer; padding: 12px 0; font: 700 16px var(--display); text-transform: uppercase; color: var(--navy); }
.j5a[open] { padding-bottom: 6px; }
.j5b li::before { content: counter(j5); font: 700 20px/1.1 var(--display); color: var(--accent); }
@media (max-width: 480px) { .t-comp th, .t-comp td { padding: 7px 5px; } .t-comp th { letter-spacing: 0; } .t-comp td.l, .t-comp th.l { white-space: normal; padding-left: 10px; } .t-comp td:last-child, .t-comp th:last-child { padding-right: 10px; } }
.ev-g { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; } .ev-c { min-width: 0; } .ev-c h4 { margin: 0 0 4px; font: 700 15px var(--display); text-transform: uppercase; color: var(--navy); }
@media (max-width: 800px) { .ev-g { grid-template-columns: 1fr; } }
.ab-sub .tabs { flex: 1; min-width: 0; }
.sb-b { flex: none; display: flex; align-items: center; gap: 7px; margin: 6px 0; padding: 0 12px; border: 1px solid rgba(255,255,255,.22); background: transparent; color: #fff;
  font: 500 13px var(--display); text-transform: uppercase; letter-spacing: .03em; cursor: pointer; }
.sb-b svg { width: 15px; height: 15px; } .sb-b:hover, .sb-b[aria-expanded="true"] { background: rgba(255,255,255,.12); }
.sb-b:focus-visible, #sb-q:focus-visible { outline: 3px solid var(--sky); outline-offset: 1px; }
.sb-p { position: absolute; left: 0; right: 0; top: 100%; background: #14293f; border-top: 1px solid rgba(255,255,255,.1); box-shadow: 0 14px 24px -10px rgba(0,0,0,.55); }
.sb-p .sb-in { display: block; padding-block: 12px 14px; }
#sb-q { width: 100%; max-width: 520px; height: 42px; padding: 0 12px; border: 1px solid rgba(255,255,255,.3); background: #fff; color: #0b1a2a; font: 500 16px var(--body); }
#sb-r { list-style: none; margin: 8px 0 0; padding: 0; max-width: 520px; }
#sb-r a { display: grid; grid-template-columns: 22px minmax(0, 1fr) auto; align-items: center; gap: 10px; padding: 8px 6px; color: #fff; text-decoration: none; border-top: 1px solid rgba(255,255,255,.08);
  transition: background-color .15s, transform .15s; }
#sb-r a:hover, #sb-r a:focus-visible, #sb-r a.sel { background: rgba(255,255,255,.1); outline: none; transform: translateX(3px); }
#sb-r a.sel { box-shadow: inset 3px 0 0 #f0b23e; }
#sb-r .sb-tx { display: grid; min-width: 0; }
#sb-r b { font: 500 15px var(--body); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } #sb-r small { font-size: 12.5px; color: #a9bccd; }
#sb-r b mark { background: rgba(240,178,62,.3); color: #fff; padding: 0 1px; border-radius: 2px; }
#sb-r .sb-h { padding: 10px 6px 4px; font: 700 11px var(--display); letter-spacing: .1em; text-transform: uppercase; color: #f0b23e; }
#sb-r .sb-pv { display: flex; align-items: center; gap: 8px; white-space: nowrap; }
#sb-r .sb-pv em { font: 400 18px/1 var(--titular, "Anton", sans-serif); font-style: normal; color: #fff; }
#sb-r .sb-fm { display: flex; gap: 2px; } #sb-r .sb-fm i { width: 15px; height: 15px; display: grid; place-items: center; font: 700 9px var(--display); font-style: normal; color: #fff; border-radius: 2px; }
#sb-r .sb-fm i.G { background: #1b7a43; } #sb-r .sb-fm i.E { background: #6b7783; } #sb-r .sb-fm i.P { background: #b8322a; }
#sb-r .sb-fm i.ult { width: 17px; height: 17px; box-shadow: 0 0 0 1.5px #14293f, 0 0 0 3px #f0b23e; margin-right: 2px; }
@media (prefers-reduced-motion: no-preference) { #sb-r li[style] { animation: sb-entra .25s ease-out backwards; animation-delay: calc(var(--i, 0) * 30ms); } }
@keyframes sb-entra { from { opacity: 0; transform: translateY(-4px); } }
@media (max-width: 560px) { #sb-r .sb-fm { display: none; } }
#sb-r .sb-n { padding: 8px 6px; font-size: 13.5px; color: #a9bccd; } .sb-0 { width: 22px; }
@media (max-width: 560px) { .sb-b span { display: none; } .sb-b { padding: 0 10px; } }
.ab-sub .tabs { display: flex; overflow-x: auto; scrollbar-width: none; margin-left: -13px; }
.ab-sub .tabs a { padding: 0 13px; font-size: 13.5px; border-bottom-width: 3px; }
.ab-sub .tabs a[aria-current="page"] { background: transparent; border-bottom-color: #fff; }
.ab-sub .tabs a.tab-int { color: #f5c26b; } .ab-sub .tabs a.tab-int[aria-current="page"] { border-bottom-color: #f5c26b; }
.int-note { border-left: 3px solid #f5c26b; padding-left: 10px; }
.int-nav { display: flex; flex-wrap: wrap; gap: 6px; margin: 4px 0 8px; } .int-nav a { padding: 6px 10px; border: 1px solid var(--line-2); background: var(--surface); font: 700 12.5px var(--display); text-transform: uppercase; color: var(--navy); text-decoration: none; } .int-nav a:hover { border-color: var(--navy); }
@media (max-width: 760px) {
  .appbar { position: relative; }
  .ab-top .ab-in { flex-wrap: wrap; gap: 0; min-height: 0; }
  .ab-top .brand { min-height: 44px; font-size: 15.5px; }
  .appbar .lg-switch { margin-left: 0; flex-basis: 100%; margin-left: -14px; margin-right: -16px; padding-right: 16px; }
  .appbar .lg-switch a, .appbar .lg-switch span { padding: 9px 14px; font-size: 12.5px; }
  .ab-sub { position: sticky; top: env(safe-area-inset-top, 0px); z-index: 20; }
  .ab-sub .tabs { margin-right: -16px; padding-right: 16px; }
  .ab-sub .tabs a { padding: 11px 12px; font-size: 12.5px; } }
.wrap { max-width: 1200px; padding-block: 22px 60px; gap: 0; }
#inicio { display: grid; }
.view { display: grid; gap: 26px; }
h2 { font: 700 20px var(--display); text-transform: uppercase; letter-spacing: .01em; color: var(--navy); }
.pagehead { display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between; gap: 8px 24px; padding-bottom: 8px; border-bottom: 2px solid var(--navy); }
.pagehead h1 { font: 700 28px/1.1 var(--display); text-transform: uppercase; color: var(--navy); margin: 0; }
.eyebrow { font: 500 12px var(--body); letter-spacing: .04em; text-transform: uppercase; color: var(--muted); }
.sec-head { display: grid; gap: 4px; justify-content: start; }
.sec-head p { font-size: 13.5px; }
.panel, .match, .combo, .stat, .tbl-wrap, .chart { border: 1px solid var(--line); background: var(--surface); }
.panel { padding: 14px 16px; }
.panel h3 { font: 700 13px var(--display); text-transform: uppercase; letter-spacing: .04em; color: var(--navy); }
.chip { font: 500 11px var(--body); padding: 2px 7px; background: transparent; }
th { font: 500 11px var(--body); text-transform: uppercase; letter-spacing: .03em; color: var(--muted); background: var(--surface-2); }
th, td { padding: 7px 10px; } td { font: 14px var(--body); font-variant-numeric: tabular-nums; }
.stat .v { font: 700 26px/1.1 var(--display); } .stat .l { font-size: 12px; }
.bar { height: 22px; font: 700 12px var(--display); gap: 1px; } .bar span { color: #fff; } .bar .h { background: var(--home); } .bar .d { background: var(--draw); } .bar .a { background: var(--away); }
.legend b, .kv dd, .combo-head .big, .mscore { font-family: var(--display); }
.dtitle { font: 700 clamp(26px, 4.5vw, 38px)/1.1 var(--display); text-transform: uppercase; color: var(--navy); }
.teams .t { font: 700 20px/1.15 var(--display); text-transform: uppercase; }
.pp-btn { background: var(--navy); color: #fff; } .pp-btn.again { background: transparent; color: var(--navy); border: 1px solid var(--navy); }
summary { color: var(--accent); }
details.panel > summary { color: var(--navy); font: 700 13px var(--display); text-transform: uppercase; }
a { color: var(--accent); }
footer { padding-top: 24px; border-top: 1px solid var(--line); font-size: 12px; }
/* jornada */
.jgrid { display: grid; grid-template-columns: minmax(0, 1fr) 300px; gap: 24px; align-items: start; }
.jmain { display: grid; gap: 14px; min-width: 0; }
.box.ldr > details.pl-dd > summary { margin: 10px 12px 12px !important; }
.jh { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 12px; border-bottom: 2px solid var(--navy); padding-bottom: 8px; }
.jh.jh2 { margin-top: 34px; }
.jh h1 { margin: 0; font: 700 28px var(--display); text-transform: uppercase; color: var(--navy); }
.jmeta { color: var(--muted); font-size: 12.5px; }
.jh .jnav { margin-left: auto; gap: 0; }
.jnav button, .jnav select { height: 32px; border: 1px solid var(--line); background: var(--surface); font: 500 14px var(--display); color: var(--fg); }
.jnav button { width: 32px; } .jnav select { margin: 0 -1px; padding: 0 8px; }
.jd { gap: 0; }
.jd > * + * { margin-top: 14px; }
.hero { position: relative; color: #fff; overflow: hidden; background: repeating-linear-gradient(90deg, var(--pitch) 0 8.33%, var(--pitch-2) 8.33% 16.66%); }
.hero::before { content: ""; position: absolute; inset: 14px; border: 2px solid var(--pitch-line); }
.hero::after { content: ""; position: absolute; left: 50%; top: 14px; bottom: 14px; border-left: 2px solid var(--pitch-line); }
.hero .cc { position: absolute; left: 50%; top: 50%; width: 120px; height: 120px; border: 2px solid var(--pitch-line); border-radius: 50% !important; transform: translate(-50%, -50%); }
.hero .ar { position: absolute; top: 50%; width: 80px; height: 170px; border: 2px solid var(--pitch-line); transform: translateY(-50%); }
.hero .ar.l { left: 14px; border-left: 0; } .hero .ar.r { right: 14px; border-right: 0; }
.hero .in2 { position: relative; z-index: 2; display: grid; grid-template-columns: 1fr 1fr; padding: 26px 36px 22px; min-height: 330px; }
.hero .lab { grid-column: 1 / -1; align-self: start; display: flex; justify-content: space-between; align-items: center; font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .06em; }
.hero .lab span:first-child { background: var(--navy); padding: 4px 9px; }
.hero .t { display: flex; align-items: center; gap: 14px; align-self: center; color: #fff; text-decoration: none; }
.hero .t.r { justify-content: flex-end; text-align: right; }
.hero .t .cr { background-color: rgba(255,255,255,.92); padding: 6px; box-shadow: 0 3px 8px rgba(0,0,0,.3); }
.hero .t b { display: block; font: 700 28px/1 var(--display); text-transform: uppercase; text-shadow: 0 2px 8px rgba(0,0,0,.3); }
.hero .t em { font: 700 18px var(--display); font-style: normal; }
.hero .ball { position: absolute; top: 57%; width: 34px; height: 34px; transform: translate(-50%, -50%); z-index: 3; border-radius: 50% !important;
  background: radial-gradient(circle at 35% 35%, #fff 0 40%, #dedede 41%); box-shadow: 0 6px 12px rgba(0,0,0,.35); }
.hero .ball::after { content: ""; position: absolute; inset: 10px; background: #1a1a1a; clip-path: polygon(50% 0, 100% 38%, 82% 100%, 18% 100%, 0 38%); }
.hero .foot { grid-column: 1 / -1; align-self: end; display: grid; font-size: 13px; background: rgba(18,38,58,.86); margin-top: 14px; }
.hero .foot > div { padding: 9px 12px; } .hero .foot > div + div { border-left: 1px solid rgba(255,255,255,.15); }
.hero .foot small { display: block; font: 700 10.5px var(--display); text-transform: uppercase; letter-spacing: .06em; color: var(--sky); margin-bottom: 2px; }
.potd { display: grid; grid-template-columns: auto 1fr auto; align-items: center; gap: 4px 16px; padding: 12px 16px; background: var(--surface);
  border: 1px solid var(--line); border-left: 4px solid var(--navy); color: var(--fg); text-decoration: none; }
.potd .pl { font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--navy); }
.potd .pv { font-size: 14px; } .potd .pv b { font-weight: 700; } .potd .pw { display: block; margin-top: 2px; font-size: 13px; color: var(--muted); }
.potd .pp { font: 700 22px var(--display); color: var(--good); text-align: right; display: grid; line-height: 1.1; }
.potd .pp small { font: 400 11.5px var(--body); color: var(--muted); }
.potd .pgo { font: 700 12.5px var(--display); text-transform: uppercase; letter-spacing: .04em; color: var(--accent); white-space: nowrap; }
.tally { margin: 0; font-size: 13px; color: var(--muted); } .tally b { color: var(--fg); }
.day { margin: 14px 0 0 !important; padding: 7px 12px; background: var(--navy); color: #fff; font: 700 13px var(--display); text-transform: uppercase; letter-spacing: .04em; display: flex; gap: 10px; align-items: center; }
.day em { font-style: normal; background: var(--accent); padding: 1px 7px; font-size: 11px; }
.fxs { background: var(--surface); border: 1px solid var(--line); border-top: 0; margin-top: 0 !important; }
.fx { display: grid; grid-template-columns: 52px minmax(0, 1fr) 186px minmax(0, 1fr); gap: 14px; align-items: center; padding: 11px 12px;
  color: var(--fg); text-decoration: none; }
.fx + .fx { border-top: 1px solid var(--line); }
.fx:hover { background: var(--surface-2); }
.fx .tm { font: 500 13px var(--display); color: var(--muted); }
.tq { display: flex; align-items: center; gap: 10px; min-width: 0; }
.tq.h { justify-content: flex-end; text-align: right; }
.nm { display: grid; gap: 3px; min-width: 0; }
.nm b { font: 700 16px var(--display); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.tq.h .fm { justify-content: flex-end; }
.fm { display: flex; gap: 2px; }
.fm i { width: 14px; height: 14px; font: 700 9px/14px var(--body); color: #fff; text-align: center; font-style: normal; }
.fG { background: var(--good); } .fE { background: var(--draw); } .fP { background: var(--bad); }
.cr { object-fit: contain; flex: none; }
.cr-x { display: inline-grid; place-items: center; background: var(--surface-2); color: var(--muted); font: 700 10px var(--display); }
.mid { display: grid; justify-items: center; gap: 3px; }
.ox { display: grid; grid-template-columns: repeat(3, 1fr); border: 1px solid var(--line); width: 100%; }
.ox .o { text-align: center; font: 700 15px var(--display); padding: 4px 0; color: var(--muted); }
.ox .o small { display: block; font: 500 10px var(--body); color: var(--muted); }
.ox .o + .o { border-left: 1px solid var(--line); }
.ox .o.on { background: var(--navy); color: #fff; } .ox .o.on small { color: var(--navy-ink); }
.ox .o { padding: 8px 0; font-size: 17px; } .ox .o.on.f1 { background: #5c7590; } .ox .o.on.f2 { background: #2f4a66; } .ox .o.on.f3 { background: var(--navy); }
.ph-pr .ph-v { font: 700 15px var(--display); text-transform: uppercase; letter-spacing: .04em; color: #fff; }
.ph-pl .fav small { color: #fff !important; font-size: 12.5px; }
.sc { font: 700 22px var(--display); color: var(--navy); letter-spacing: .02em; } .sc i { font-style: normal; padding: 0 4px; color: var(--muted); }
.hit { font: 700 10.5px var(--display); text-transform: uppercase; letter-spacing: .04em; padding: 1px 6px; }
.hit.yes { background: #e3f1e8; color: var(--good); } .hit.no { background: #eef1f4; color: var(--muted); }
.jsum { margin-top: 18px !important; }
.jside { position: static; }
.box { background: var(--surface); border: 1px solid var(--line); }
.box h4 { margin: 0; padding: 8px 12px; background: var(--navy); color: #fff; font: 700 13px var(--display); text-transform: uppercase; letter-spacing: .04em; }
.stand table { font-size: 13px; } .stand th { text-align: right; padding: 6px 8px; background: transparent; } .stand th.l { text-align: left; }
.stand td { padding: 5px 8px; border-bottom: 1px solid #edf0f3; text-align: right; font-size: 13px; }
.stand td.n { color: var(--muted); width: 30px; border-left: 3px solid transparent; }
.stand td.tn { text-align: left; display: flex; align-items: center; gap: 7px; font-weight: 500; white-space: nowrap; }
.stand td.tn span { overflow: hidden; text-overflow: ellipsis; max-width: 150px; }
/* flecha de puestos de la última jornada (10/12/2026) */
.mvp { flex: none; display: inline-block; margin-left: auto; padding: 2px 5px; border-radius: 3px; font: 700 11px/1.2 var(--display); font-style: normal; white-space: nowrap; }
.mvp.up { color: #fff; background: #1b7a43; } .mvp.dn { color: #fff; background: #b8322a; } .mvp.eq { color: #6b7785; padding: 2px 7px; }
.stand td.p { font-weight: 700; }
.stand tr.z1 td.n { border-left-color: #1e7a3c; } .stand tr.z2 td.n { border-left-color: #1f5fae; } .stand tr.z3 td.n { border-left-color: #c62828; }   /* zonas clásicas en todo el panel (14/12/2026) */
.stand .leg { display: flex; flex-wrap: wrap; gap: 4px 12px; padding: 8px 12px; font-size: 11.5px; color: var(--muted); }
.stand .leg i { display: inline-block; width: 9px; height: 9px; margin-right: 4px; vertical-align: -1px; }
.stand .leg i.z1 { background: #1e7a3c; } .stand .leg i.z2 { background: #1f5fae; } .stand .leg i.z3 { background: #c62828; }
@media (max-width: 960px) {
  .jgrid { grid-template-columns: 1fr; } .jside { position: static; }
  .fx { grid-template-columns: minmax(0, 1fr) 128px minmax(0, 1fr); row-gap: 6px; }
  .fx .tm { grid-column: 1 / -1; }
  .tq { flex-direction: column-reverse; gap: 4px; text-align: center; justify-content: center; }
  .tq.a { flex-direction: column; } .tq.h .fm, .tq.a .fm { justify-content: center; } .nm { justify-items: center; }
  .nm b { font-size: 14px; max-width: 100%; }
  .hero .t b { font-size: 18px; } .hero .in2 { padding: 22px; min-height: 0; } .hero .ball { display: none; } .hero .lab { flex-direction: column; align-items: flex-start; gap: 4px; } .hero .foot { grid-template-columns: 1fr !important; }
  .hero .foot > div + div { border-left: 0; border-top: 1px solid rgba(255,255,255,.15); }
  .potd { grid-template-columns: 1fr auto; } .potd .pl { grid-column: 1 / -1; }
  .jh .jnav { margin-left: 0; }
}
/* 21/12/2026 (P4, y la apuesta de vuelta arriba): orden de Jornada en el móvil: partido de la jornada, goleadores, la apuesta, partidos por día,
   clasificación, el resumen, Pichichi, Asistencias, Rachas y, al final, las designaciones. Las cajas de las dos columnas se sueltan en una
   sola columna con `order` */
@media (max-width: 960px) {
  .jgrid { display: flex; flex-direction: column; gap: 14px; align-items: stretch; }
  .jgrid > .jmain, .jgrid > .jside, .jgrid #jornadas, .jgrid .jd:not([hidden]) { display: contents; }
  .jgrid .jd > *, .jgrid .jside > * { margin-top: 0 !important; margin-bottom: 0 !important; min-width: 0; }
  .jgrid .jd .ph-hero { order: 1; } .jgrid .jd .st-pl { order: 2; } .jgrid .jd > .potd { order: 3; } .jgrid .jd > .jdays { order: 4; } .jgrid .jd > .jx-ext { order: 5; }
  .jgrid .jside > .stand { order: 6; } .jgrid .jd > .j5, .jgrid .jd > .j5b { order: 7; }
  .jgrid .jside > .ld1 { order: 8; } .jgrid .jside > .rcs { order: 9; } .jgrid .jside > .ldr:not(.ld1):not(.rcs) { order: 9; }
  .jgrid .jd > .jx-arb { order: 11; }
}
.hero .hmid { position: absolute; left: 50%; top: 50%; transform: translate(-50%, -60%); text-align: center; z-index: 3; display: grid; gap: 6px; justify-items: center; }
.hero .hsc { font: 700 54px/1 var(--display); background: var(--navy); padding: 6px 18px; letter-spacing: .02em; } .hero .hsc i { font-style: normal; padding: 0 6px; color: var(--sky); }
.hero .hhit { font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .05em; padding: 3px 8px; }
.hero .hhit.yes { background: #e3f1e8; color: var(--good); } .hero .hhit.no { background: #eef1f4; color: var(--muted); }
.mban { display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; gap: 18px; background: var(--navy); color: #fff; padding: 22px 26px; }
.mban .mbt { display: flex; align-items: center; gap: 16px; min-width: 0; } .mban .mbt.a { flex-direction: row-reverse; text-align: right; }
.mban .mbt .cr { background-color: #fff; padding: 8px; }
.mban .mbt b { font: 700 clamp(20px, 3vw, 30px)/1.05 var(--display); text-transform: uppercase; }
.mban .mc { display: grid; justify-items: center; gap: 4px; text-align: center; }
.mban .mvs { font: 700 26px var(--display); color: var(--sky); } .mban .msc { font: 700 44px/1 var(--display); letter-spacing: .03em; }
.mban small { color: var(--navy-ink); font-size: 12.5px; max-width: 34ch; }
.cmp { gap: 12px; }
.cmp-r { display: grid; grid-template-columns: 52px minmax(0, 1fr) 52px; grid-template-rows: auto auto; gap: 5px 10px; align-items: center; padding: 8px 0; border-top: 1px solid var(--line); }
.cmp-r small { grid-column: 2; grid-row: 1; text-align: center; font: 700 11px var(--display); color: var(--muted); text-transform: uppercase; letter-spacing: .1em; }
.cmp-r .va, .cmp-r .vb { grid-row: 1 / span 2; font: 400 20px/1 var(--titular, var(--display)); color: var(--fg); white-space: nowrap; } .cmp-r .va { grid-column: 1; } .cmp-r .vb { grid-column: 3; text-align: right; } .cmp-r .w { color: var(--navy); }
.cmp-r .bars { grid-column: 2; grid-row: 2; display: flex; gap: 2px; height: 8px; } .cmp-r .bars i { display: block; height: 100%; }
.cmp-r .ba { background: var(--ch, var(--home)); margin-left: auto; } .cmp-r .bb { background: var(--ca, var(--away)); }
.cmp-r .bars { justify-content: center; }
.pr-p .cmp-r { grid-template-columns: 84px minmax(0, 1fr) 84px; }
.sp-pn .surp { border: 0; padding: 0; margin: 0; background: transparent; } .sp-pn .surp > h3 { display: none; }
.cr-p .cr-col { min-width: 0; } .cr-p .cmp-r { grid-template-columns: 72px minmax(0, 1fr) 72px; }
.cr-p .cmp-r .va, .cr-p .cmp-r .vb { align-self: center; }
.cmp-r .cr-rg { display: block; margin-top: 4px; font: 500 11px/1.1 var(--body); font-style: normal; color: var(--muted); letter-spacing: 0; text-transform: none; white-space: nowrap; }
.cr-fl { margin: 14px 0 0; padding-top: 12px; border-top: 1px solid var(--line); font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .08em; color: var(--muted); }
.cr-fl b { font: 400 20px/1 var(--titular, var(--display)); color: var(--navy); letter-spacing: 0; margin: 0 4px 0 6px; vertical-align: -2px; }
.cr-fl span { font: 500 12.5px var(--body); text-transform: none; letter-spacing: 0; }
.cr-leg { margin: 10px 0 0; }
.cmp-hd { display: flex; justify-content: space-between; align-items: center; gap: 10px; margin: 0 0 4px; }
.cmp-hd span { display: flex; align-items: center; gap: 7px; min-width: 0; } .cmp-hd span.a { justify-content: flex-end; }
.cmp-hd b { font: 400 17px/1.3 var(--titular, var(--display)); text-transform: uppercase; color: var(--navy); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.cmp-hd i.sw { flex: none; width: 12px; height: 12px; display: inline-block; background: var(--ch, var(--home)); } .cmp-hd i.sw.a { background: var(--ca, var(--away)); }
@media (max-width: 960px) { .mban { padding: 16px; gap: 10px; } .mban .mbt { flex-direction: column; text-align: center; gap: 6px; } .mban .mbt.a { flex-direction: column; text-align: center; }
  .mban .mbt .cr { width: 48px; height: 48px; } .mban .msc { font-size: 32px; } .hero .hmid { position: static; transform: none; grid-column: 1 / -1; margin: 8px 0; }
  .hero .t { flex-direction: column; gap: 6px; text-align: center; } .hero .t.r { flex-direction: column-reverse; text-align: center; justify-content: center; } .hero .t .cr { width: 44px; height: 44px; } .hero .t b { font-size: 16px; } }
.stadium { display: block; position: relative; padding: 64px 74px; color: #fff; text-decoration: none; border-radius: 110px / 90px !important;
  background:
    radial-gradient(circle at 7% 12%, #fffbe0 0 5px, rgba(255,251,224,.35) 6px, transparent 16px),
    radial-gradient(circle at 93% 12%, #fffbe0 0 5px, rgba(255,251,224,.35) 6px, transparent 16px),
    radial-gradient(circle at 7% 88%, #fffbe0 0 5px, rgba(255,251,224,.35) 6px, transparent 16px),
    radial-gradient(circle at 93% 88%, #fffbe0 0 5px, rgba(255,251,224,.35) 6px, transparent 16px),
    radial-gradient(circle, rgba(0,0,0,.22) 1px, transparent 1.6px) 0 0 / 5px 5px,
    var(--tc);
  box-shadow: inset 0 0 0 9px #1a2129, inset 0 0 0 11px rgba(255,255,255,.35), inset 0 0 0 30px rgba(0,0,0,.20),
    inset 0 0 0 33px rgba(255,255,255,.45), inset 0 0 0 52px rgba(0,0,0,.08), 0 6px 18px rgba(18,38,58,.25); }
.stadium .hero { box-shadow: 0 0 0 7px #2c6a42, 0 0 0 9px rgba(0,0,0,.35), 0 8px 18px rgba(0,0,0,.35); }
.stadium::before, .stadium::after { content: ""; position: absolute; left: 50%; width: 90px; height: 14px; transform: translateX(-50%); background: #1a2129; }
.stadium::before { top: 0; } .stadium::after { bottom: 0; }
.stadium:hover .hero { filter: brightness(1.04); }
.stadium:focus-visible { outline: 3px solid var(--accent); outline-offset: 2px; }
.stadium .hero { box-shadow: 0 0 0 3px rgba(0,0,0,.25); }
.hero .t .cr { background-color: transparent !important; padding: 0 !important; box-shadow: none !important; filter: drop-shadow(0 3px 6px rgba(0,0,0,.45)); }
.mban .mbt .cr { background-color: transparent !important; padding: 0 !important; filter: drop-shadow(0 2px 6px rgba(0,0,0,.4)); }
.hero .hhit { display: grid; text-align: center; font: 700 15px var(--display); text-transform: uppercase; letter-spacing: .02em; padding: 4px 12px; }
.hero .hhit small { font: 700 10.5px var(--display); letter-spacing: .08em; opacity: .8; }
.hit { text-transform: none; letter-spacing: 0; font-size: 11.5px; white-space: nowrap; max-width: 180px; overflow: hidden; text-overflow: ellipsis; }
@media (max-width: 960px) { .stadium { padding: 30px 22px; border-radius: 48px / 40px !important; } .stadium::before, .stadium::after { width: 50px; height: 8px; } }
.stad { display: block; color: #fff; }
.stad.lnk { cursor: pointer; } .stad.lnk:hover .st-svg { filter: brightness(1.05); } .stad:focus-visible { outline: 3px solid var(--accent); outline-offset: 2px; }
.st-field { position: relative; aspect-ratio: 5 / 3; overflow: hidden; }
.st-svg { position: absolute; inset: 0; width: 100%; height: 100%; display: block; }
.st-in { position: absolute; left: 17%; right: 17%; top: 8.7%; bottom: 8.7%; display: grid; grid-template-columns: 1fr auto 1fr; grid-template-rows: auto 1fr; align-items: center; padding: 12px 14px; }
.st-lab { grid-column: 1 / -1; align-self: start; display: flex; justify-content: space-between; font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .06em; }
.st-lab span { background: rgba(14,26,38,.82); padding: 4px 9px; }
.st-t { display: grid; justify-items: center; gap: 6px; text-align: center; }
.st-t .cr { width: 72px; height: 72px; background-color: transparent !important; filter: drop-shadow(0 3px 6px rgba(0,0,0,.5)); }
.st-t b { font: 700 24px/1.05 var(--display); text-transform: uppercase; text-shadow: 0 2px 6px rgba(0,0,0,.55); }
.st-t em { font: 700 20px var(--display); font-style: normal; background: rgba(14,26,38,.82); padding: 2px 10px; }
.st-mid { display: grid; justify-items: center; } .st-t em:empty { display: none; }
.ftab > .stad { width: 100%; max-width: 820px; justify-self: center; }
.st-mid .hsc { font: 700 54px/1 var(--display); background: var(--navy); padding: 6px 18px; } .st-mid .hsc i { font-style: normal; padding: 0 6px; color: var(--sky); }
.st-mid .hdr { display: grid; justify-items: center; font: 700 18px var(--display); background: rgba(14,26,38,.82); padding: 4px 10px; }
.st-mid .hdr small { font-size: 10.5px; letter-spacing: .08em; text-transform: uppercase; color: var(--sky); }
/* datos de debajo del Partido de la jornada, plegados (opción E, 10/12/2026) */
.st-pl { background: #fff; box-shadow: 0 12px 24px -18px rgba(18,38,58,.5); }
.st-pl-r { display: grid; }
.st-pl-r > * { display: flex; align-items: center; gap: 11px; padding: 12px 14px; min-width: 0; color: var(--fg); text-decoration: none; border: 0; background: none; font: inherit; text-align: left; }
.st-pl-r > * + * { border-left: 1px solid var(--line); }
.st-pl-r > a, .st-pl-r > button { cursor: pointer; transition: background-color .15s; }
.st-pl-r > a:hover, .st-pl-r > button:hover { background: #f6f8fa; text-decoration: none; }
.st-pl-ic { width: 26px; height: 26px; flex: none; }
.st-pl-tx { display: grid; gap: 3px; min-width: 0; }
.st-pl-tx b { font: 700 14.5px/1.2 var(--display); color: var(--navy); }
.st-pl-tx b.q { font: 500 14px/1.3 var(--body); text-align: left; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.st-pl-tx small { font: 700 11px var(--display); text-transform: uppercase; letter-spacing: .05em; color: #4f5b67; }
.st-pl-v { font-style: normal; margin-left: auto; display: inline-flex; align-items: center; gap: 5px; font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--navy); white-space: nowrap; }
.st-pl-v::before { content: "Ver"; } .st-pl-b[aria-expanded="true"] .st-pl-v::before { content: "Cerrar"; }
.st-pl-v svg { width: 12px; height: 12px; fill: none; stroke: currentColor; stroke-width: 2.4; transition: transform .2s; }
.st-pl-b[aria-expanded="true"] { background: #f1f4f7; box-shadow: inset 0 -3px 0 #f0b23e; }
.st-pl-b[aria-expanded="true"] .st-pl-v svg { transform: rotate(180deg); }
.st-pl-u { display: inline-flex; align-items: center; gap: 5px; flex: none; }
.st-pl-u .cr { width: 24px; height: 24px; }
.st-pl-s { display: inline-flex; align-items: center; gap: 3px; white-space: nowrap; background: var(--navy); color: #fff; font: 400 16px/1 var(--titular, "Anton", sans-serif); letter-spacing: .02em; padding: 5px 7px; box-shadow: inset 0 -2px 0 #f0b23e; }
.st-pl-s i { font-style: normal; color: #ffd28a; }
.st-pl-d { padding: 14px 16px 16px; border-top: 1px solid var(--line); }
.st-pl-d.entra { animation: stpl-in .3s cubic-bezier(.2,.7,.2,1) backwards; }
/* B1 (20/12/2026): tira del partido ya jugado, con los goleadores y el paso a la crónica */
.st-pl-g { display: grid; gap: 5px; min-width: 0; }
.st-pl-g small { font: 700 11px var(--display); text-transform: uppercase; letter-spacing: .05em; color: #4f5b67; }
.pj-eq { display: flex; align-items: flex-start; gap: 7px; min-width: 0; font: 500 14px/1.3 var(--body); }
.pj-eq .cr { flex: none; margin-top: 1px; } .pj-n { min-width: 0; } .pj-n .nw { color: #4f5b67; font-weight: 700; }
.st-pl-j .st-pl-r > a.st-pl-cr { white-space: nowrap; justify-content: center; font: 700 12.5px var(--display); text-transform: uppercase; letter-spacing: .05em; }
@media (max-width: 760px) { .st-pl-j .st-pl-r { grid-template-columns: minmax(0, 1fr) !important; } .st-pl-j .st-pl-r > * + * { border-left: 0; border-top: 1px solid var(--line); } }
@keyframes stpl-in { from { opacity: 0; transform: translateY(-6px); } }
.st-pl-d .bj-f { grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px 18px; }
.st-pl-d .bjt h5 { font-size: 13.5px; gap: 7px; margin-bottom: 7px; }
.st-pl-d .bjt h5 .cr { width: 22px; height: 22px; }
.st-pl-d .bjt li { font-size: 14.5px; padding-left: 15px; gap: 2px; }
.st-pl-d .bjt li b { font-weight: 700; color: var(--navy); }
.st-pl-d .bjt li span { font-size: 13px; color: #4f5b67; line-height: 1.4; text-align: justify; hyphens: auto; -webkit-hyphens: auto; }
@media (max-width: 960px) { .st-pl-r { grid-template-columns: 1fr !important; } .st-pl-r > * + * { border-left: 0; border-top: 1px solid var(--line); } }
@media (prefers-reduced-motion: reduce) { .st-pl-d.entra { animation: none; } .st-pl-r > *, .st-pl-v svg { transition: none; } }
.day.otras { background: var(--accent); }
.fx-o { padding: 6px 14px 0; font: 700 11.5px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--muted); background: var(--surface); }
@media (max-width: 960px) { .st-field { aspect-ratio: auto; min-height: 250px; } .st-in { position: relative; inset: auto; left: 0; right: 0; padding: 50px 26px 44px; gap: 8px; }
  .st-t .cr { width: 46px; height: 46px; } .st-t b { font-size: 15px; } .st-t em { font-size: 16px; } .st-mid .hsc { font-size: 34px; padding: 4px 10px; }
  .st-lab { flex-direction: column; align-items: flex-start; gap: 4px; } }
.ldr.lk { display: block; color: inherit; text-decoration: none; } .ldr.lk:hover h4 { background: #1d3a57; }
.ldr-more { display: block; padding: 7px 12px; font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .04em; color: var(--accent); border-top: 1px solid #edf0f3; }
.st-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); background: var(--surface); border: 1px solid var(--line); border-top: 4px solid var(--navy); }
.st-kpis div { padding: 14px 16px; display: grid; gap: 3px; } .st-kpis div + div { border-left: 1px solid var(--line); }
.st-kpis b { font: 700 32px/1 var(--display); color: var(--navy); } .st-kpis span { font-size: 12.5px; color: var(--muted); }
.st-nav { display: flex; gap: 0; margin: 16px 0 4px; border-bottom: 2px solid var(--navy); }
.st-nav a { padding: 8px 14px; font: 700 13px var(--display); text-transform: uppercase; letter-spacing: .04em; color: var(--navy); text-decoration: none; }
.st-nav a:hover { background: var(--navy); color: #fff; }
/* B19 (20/12/2026): el índice de Estadísticas, fijo bajo la barra como el menú de apartados de la ficha de jugador */
html body nav.st-nav { position: sticky; top: var(--ab-h, 0px); z-index: 15; display: flex; flex-wrap: nowrap; overflow-x: auto; scrollbar-width: none; gap: 0;
  margin: 16px 0 14px; border-bottom: 0; background: #1b3550; box-shadow: 0 10px 18px -14px rgba(8,18,30,.7); }
nav.st-nav::-webkit-scrollbar { display: none; }
html body nav.st-nav a { position: relative; flex: none; display: flex; align-items: center; min-height: 46px; padding: 0 15px; white-space: nowrap; background: none;
  font: 700 12.5px var(--display); letter-spacing: .12em; text-transform: uppercase; color: #b3c1d0 !important; transition: color .15s, background-color .15s; }
nav.st-nav a::after { content: ""; position: absolute; left: 15px; right: 15px; bottom: 7px; height: 3px; background: #f0b23e; transform: skewX(-24deg) scaleX(0); transition: transform .2s; }
html body nav.st-nav a:hover { color: #fff !important; background: rgba(255,255,255,.06); }
html body nav.st-nav a.on { color: #fff !important; } nav.st-nav a.on::after { transform: skewX(-24deg) scaleX(1); }
nav.st-nav a:focus-visible { outline: 2px solid #f0b23e; outline-offset: -2px; }
.st-sec, #t-acaba, #t-records, #t-jornadas, #t-calendario, #t-liga { scroll-margin-top: calc(var(--ab-h, 0px) + 58px); }
#t-jornadas { grid-template-columns: minmax(0, 1fr); }   /* en una tableta la fila de tarjetas ensanchaba la página entera (25/12/2026) */
#t-jornadas .j5-tabs { margin: 0 0 12px; }
@media (max-width: 760px) { html body nav.st-nav { margin-inline: -16px; padding-inline: 4px; } html body nav.st-nav a { min-height: 44px; padding: 0 12px; letter-spacing: .08em; } nav.st-nav a::after { left: 12px; right: 12px; } }
@media (prefers-reduced-motion: reduce) { nav.st-nav a, nav.st-nav a::after { transition: none; } }
.st-sec { margin-top: 14px; } .st-sec h2 { margin: 0 0 10px; font: 700 22px var(--display); color: var(--navy); text-transform: uppercase; }
.st-ctl { display: flex; flex-wrap: wrap; gap: 8px; justify-content: space-between; align-items: center; margin-bottom: 10px; }
.st-q { display: flex; flex-wrap: wrap; gap: 0; border: 1px solid var(--navy); }
.st-q button { border: 0; background: var(--surface); color: var(--navy); padding: 7px 12px; font: 700 12.5px var(--display); text-transform: uppercase; letter-spacing: .03em; cursor: pointer; }
.st-q button + button { border-left: 1px solid var(--line); } .st-q button[aria-pressed="true"] { background: var(--navy); color: #fff; }
.st-team { padding: 7px 10px; border: 1px solid var(--line-2); background: var(--surface); font: 500 13px var(--body); }
.tblw { overflow-x: auto; }
table.sortt { width: 100%; border-collapse: collapse; font-size: 13px; font-variant-numeric: tabular-nums; }
.sortt th { text-align: right; padding: 7px 8px; font: 700 11.5px var(--display); text-transform: uppercase; letter-spacing: .03em; color: var(--muted); border-bottom: 2px solid var(--navy); white-space: nowrap; background: transparent; }
.sortt th[data-k] { cursor: pointer; } .sortt th[data-k]:hover { color: var(--navy); }
.sortt th[aria-sort] { color: var(--navy); } .sortt th[aria-sort="descending"]::after { content: " ▾"; } .sortt th[aria-sort="ascending"]::after { content: " ▴"; }
.sortt th.l, .sortt td.l { text-align: left; }
.sortt td { padding: 6px 8px; border-bottom: 1px solid #edf0f3; text-align: right; white-space: nowrap; }
a.pl { color: inherit; text-decoration: none; font-weight: 600; }
a.lu-a { cursor: pointer; text-decoration: none; } a.lu-a > g { transform-box: fill-box; transform-origin: 50% 35%; transition: transform .16s ease; }
a.lu-a:hover > g, a.lu-a:focus-visible > g { transform: scale(1.16); } a.lu-a:hover text { text-decoration: none; }
@media (prefers-reduced-motion: reduce) { a.lu-a > g { transition: none; } }
.ldr li a.pl { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .ldr a.ldr-more { display: block; text-decoration: none; }
.sortt td.rk { color: var(--muted); width: 28px; } .sortt td.pn { display: flex; align-items: center; gap: 7px; font-weight: 500; } .sortt td.tm { color: var(--muted); }
.sortt td.on { font-weight: 700; color: var(--navy); background: #f2f6fa; } .sortt td.bst { font-weight: 700; color: var(--navy); }
.sortt td[data-v] { --b: 0; background-image: linear-gradient(var(--line-2), var(--line-2)); background-repeat: no-repeat; background-position: left 8px bottom 2px;
  background-size: calc(var(--b) * (100% - 16px)) 3px; padding-bottom: 8px; min-width: 46px; }
.sortt td[data-v].on { background-image: linear-gradient(var(--accent), var(--accent)); }
.tblw.fit { overflow-x: visible; }
/* Estadísticas: tabla de pizarra (elegida el 10/12/2026) */
.st-sec .sortt th { background: var(--navy); color: #fff; border-bottom: 0; padding: 10px 8px; font: 700 11px var(--display); letter-spacing: .08em; }
.st-sec .sortt th[data-k]:hover { color: #fff; background: #1b3550; }
.st-sec .sortt th[aria-sort], .st-sec .sortt th.on, .st-sec .tblw.fit .sortt thead th.on { color: #fff; background: #0b1a2a; box-shadow: inset 0 -3px 0 #f0b23e; }
.st-sec .tblw.fit .sortt thead th { background: var(--navy); box-shadow: none; }
.st-sec .sortt td { padding: 9px 8px 11px; font: 400 14px var(--display); border-bottom: 1px solid var(--line); }
.st-sec .sortt td.bst { color: #12263a; background: linear-gradient(transparent 58%, rgba(240,178,62,.5) 58% 88%, transparent 88%) center / calc(100% - 10px) 100% no-repeat; }   /* el mejor de la columna, subrayado en ámbar (la letra estrecha no tiene negrita) */
.st-sec .sortt td.rk { width: 44px; text-align: center; font: 400 15px var(--titular, var(--display)); color: var(--navy); }
.st-sec .sortt tr.pod td.rk { background: linear-gradient(105deg, transparent 0 calc(50% - 15px), #f0b23e calc(50% - 12px) calc(50% + 15px), transparent calc(50% + 18px)) center / 100% 26px no-repeat; color: #12263a; }
.st-sec .sortt td.pn { gap: 10px; white-space: normal; } .st-sec .pn-x { display: grid; line-height: 1.2; min-width: 0; }
.st-sec .pn-x a.pl { font: 600 14.5px var(--body); color: var(--fg); justify-self: start; } .st-sec .pn-x small { color: var(--muted); font: 400 12px var(--body); }
.st-sec .sortt td.tm, .st-sec .sortt:has(td.tm) th:nth-child(3) { display: none; }
.st-sec .sortt .xc:not(.on) { display: none; }
.st-sec .sortt td.on { font: 400 18px var(--titular, var(--display)); color: var(--navy); background-color: #f3f6fa; }
.st-sec .sortt tbody tr:hover td { background-color: #eef3f8; }
.st-sec .st-q { border: 0; } .st-sec .st-q button { border: 1px solid var(--line); margin: 0 -1px -1px 0; padding: 8px 14px; letter-spacing: .08em; }
.st-sec .st-q button + button { border-left: 1px solid var(--line); }
.st-sec .st-q button[aria-pressed="true"] { background: var(--navy); color: #fff; border-color: var(--navy); box-shadow: inset 0 -3px 0 #f0b23e; }
.tblw.fit .sortt thead th { position: sticky; top: var(--ab-h, 0px); z-index: 3; background: var(--surface); border-bottom: 0; box-shadow: inset 0 -2px 0 var(--navy); }
.st-more { margin-top: 8px; border: 1px solid var(--navy); background: var(--surface); color: var(--navy); padding: 7px 14px; font: 700 12.5px var(--display); text-transform: uppercase; cursor: pointer; }
@media (max-width: 960px) { .st-kpis div + div { border-left: 0; border-top: 1px solid var(--line); } .sortt td.tm, .sortt:has(td.tm) th:nth-child(3) { display: none; } }
.st-col { display: none; } .nt-mv { display: none; }
@media (max-width: 640px) { .nt-pc { display: none; } .nt-mv { display: inline; } .sortt th[data-k]:not(.on), .sortt td[data-v]:not(.on) { display: none; } .sortt td.pn a { overflow: hidden; text-overflow: ellipsis; }
  .st-sec { grid-template-columns: minmax(0, 1fr); } .st-sec > * { min-width: 0; } .st-sec .st-ctl .st-q { display: none !important; }
  table.sortt { width: 100%; }
  .st-sec .sortt td.pn { width: 100%; max-width: 0; white-space: nowrap; overflow: hidden; }
  .st-sec .sortt td.pn .pn-in { display: flex; width: 100%; } .st-sec .pn-x { flex: 1 1 auto; min-width: 0; }
  .st-sec .pn-x a.pl, .st-sec .pn-x small { display: block; max-width: 100%; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .st-sec .sortt td.pn:not(:has(.pn-x)) .pn-in > span:last-child { min-width: 0; overflow: hidden; text-overflow: ellipsis; }
  .st-sec .sortt td.rk { min-width: 44px; }
  .sortt td[data-v].on, .sortt th.on { width: 1%; white-space: nowrap; }
  .st-col { display: block; width: 100%; margin: 0 0 8px; padding: 8px 10px; border: 1px solid var(--line-2); background: var(--surface); font: 600 14px var(--body); color: var(--fg); } .st-q { display: none; } }
.ph-hero { display: grid; grid-template-columns: minmax(0, 1fr) 300px; background: var(--surface); border: 1px solid var(--line); }
.ph-hero.noside { grid-template-columns: 1fr; }
.ph-hero.lnk { cursor: pointer; } .ph-hero.lnk:hover .ph-img { filter: brightness(1.06); }
.ph-img { position: relative; min-height: 270px; color: #fff; display: grid; }
.ph-img.ft { background: #0a1420; isolation: isolate; overflow: hidden; }
.ph-img.ft::before { content: ""; position: absolute; inset: 0; z-index: -2; background-image: var(--ft); background-repeat: no-repeat; background-size: var(--bs, cover);
  background-position: var(--bp, center); filter: saturate(1.2) contrast(1.07) brightness(1.05); transition: transform .5s; }
.ph-img.ft::after { content: ""; position: absolute; inset: 0; z-index: -1;
  background: linear-gradient(180deg, rgba(8,16,28,.42) 0%, rgba(8,16,28,.08) 30%, rgba(8,16,28,.22) 58%, rgba(8,16,28,.88) 100%); }
.ph-hero.lnk:hover .ph-img.ft::before { transform: scale(1.03); }
.ph-img.ft .ph-t b, .ph-img.ft .ph-t em, .ph-img.ft .ph-mid { text-shadow: 0 1px 2px rgba(0,0,0,.85), 0 0 16px rgba(0,0,0,.6); }
.ph-img.ft .ph-t .cr { filter: drop-shadow(0 2px 8px rgba(0,0,0,.6)); }
@media (max-width: 860px) { .ph-img.ft::before { background-size: var(--bsm, cover); background-position: var(--bpm, center); } }
.ph-hero.big .ph-img { min-height: 380px; }
.ph-ov { display: grid; grid-template-columns: 1fr auto 1fr; grid-template-rows: auto 1fr auto; align-items: center; padding: 16px 20px 30px; gap: 8px; }
.ph-lab { grid-column: 1 / -1; align-self: start; display: flex; justify-content: space-between; gap: 8px; font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .06em; }
.ph-lab span { background: rgba(14,26,38,.78); padding: 4px 9px; }
.ph-t { display: grid; justify-items: center; gap: 6px; text-align: center; }
.ph-t .cr { width: 76px; height: 76px; filter: drop-shadow(0 3px 8px rgba(0,0,0,.6)); }
.ph-t b { font: 700 22px/1.05 var(--display); text-transform: uppercase; text-shadow: 0 2px 8px rgba(0,0,0,.7); }
.ph-t em { display: grid; justify-items: center; font: 700 19px var(--display); font-style: normal; background: rgba(14,26,38,.82); padding: 4px 10px; }
.ph-t em small { font-size: 10.5px; letter-spacing: .08em; text-transform: uppercase; color: var(--sky); }
.ph-mid { display: grid; justify-items: center; }
.ph-mid .hvs { font: 700 20px var(--display); text-transform: uppercase; color: rgba(255,255,255,.85); text-shadow: 0 2px 8px rgba(0,0,0,.7); }
.ph-pr { grid-column: 1 / -1; align-self: end; background: rgba(14,26,38,.84); padding: 10px 14px 8px; display: grid; gap: 8px; }
.ph-bar { display: flex; gap: 3px; height: 8px; } .ph-bar i { display: block; } .ph-bar .h { background: #2563b8; } .ph-bar .d { background: #6b7783; } .ph-bar .a { background: #7c3aed; }
.ph-pl { display: grid; grid-template-columns: 1fr 1fr 1fr; } .ph-pl span { display: grid; gap: 1px; } .ph-pl .d { text-align: center; } .ph-pl .a { text-align: right; }
.ph-pl b { font: 700 22px/1 var(--display); color: #fff; } .ph-pl small { font: 700 11px var(--display); text-transform: uppercase; letter-spacing: .06em; color: #c9d6e2; }
.ph-pl .h small { color: #8fb4e8; } .ph-pl .a small { color: #c4a6f5; }
.ph-mid .hsc { font: 700 50px/1 var(--display); background: var(--navy); padding: 6px 16px; } .ph-mid .hsc i { font-style: normal; padding: 0 6px; color: var(--sky); }
.ph-mid .hdr { display: grid; justify-items: center; font: 700 18px var(--display); background: rgba(14,26,38,.82); padding: 4px 10px; }
.ph-mid .hdr small { font-size: 10.5px; letter-spacing: .08em; text-transform: uppercase; color: var(--sky); }
.ph-st { position: absolute; left: 12px; bottom: 8px; font: 700 11px var(--display); text-transform: uppercase; letter-spacing: .06em; opacity: .9; }
.ph-cred { position: absolute; right: 10px; bottom: 7px; font-size: 10.5px; color: rgba(255,255,255,.75); text-decoration: none; max-width: 60%; text-align: right; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.ph-cred:hover { color: #fff; text-decoration: underline; }
.ph-side { padding: 14px 16px; display: grid; align-content: start; gap: 8px; border-left: 1px solid var(--line); }
.ph-side .b3 { padding: 0 0 4px; } .ph-side .b3-l b { font-size: 18px; } .ph-side .b3-l span { display: none; } .ph-side .b3-l { font-size: 12px; }
.ph-side h4 { margin: 0; font: 700 11.5px var(--display); text-transform: uppercase; letter-spacing: .06em; color: var(--muted); }
.ph-side dl { margin: 0 0 6px; display: grid; gap: 6px; } .ph-side dl div { display: grid; grid-template-columns: 62px 1fr; gap: 8px; font-size: 13.5px; }
.ph-side dt { color: var(--muted); } .ph-side dd { margin: 0; font-weight: 500; }
.ps-team { display: grid; grid-template-columns: 26px minmax(0, 1fr) auto; gap: 9px; align-items: center; padding: 6px 0; border-top: 1px solid #edf0f3; }
.ps-team b { display: block; font: 700 14px var(--display); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } .ps-team small { color: var(--muted); font-size: 12px; }
.ps-team .fm { display: flex; gap: 2px; } .ps-team .fm i { width: 16px; height: 16px; }
.ps-team .fm i.fG { background: var(--good); } .ps-team .fm i.fE { background: #9aa6b2; } .ps-team .fm i.fP { background: var(--bad); }
@media (max-width: 860px) { .ph-hero { grid-template-columns: 1fr; } .ph-side { border-left: 0; border-top: 1px solid var(--line); }
  .ph-img { min-height: 220px; } .ph-t .cr { width: 50px; height: 50px; } .ph-t b { font-size: 15px; } .ph-t em { font-size: 15px; } .ph-mid .hsc { font-size: 32px; padding: 4px 10px; }
  .ph-lab { flex-direction: column; align-items: flex-start; } .ph-cred { max-width: 55%; } }
.sc-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap: 10px; }
.sc-card { display: grid; gap: 9px; align-content: start; padding: 13px 14px; background: var(--surface); border: 1px solid var(--line); border-top: 3px solid var(--navy); color: var(--fg); text-decoration: none; }
.sc-card.lk:hover { border-color: var(--navy); }
.sc-m { display: flex; align-items: center; gap: 6px; font: 700 12.5px var(--display); text-transform: uppercase; color: var(--muted); }
.sc-top { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.sc-cat { font: 700 11px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--muted); }
.sc-v { font: 700 10.5px var(--display); text-transform: uppercase; letter-spacing: .04em; padding: 2px 7px; white-space: nowrap; }
.sc-v.ok { background: #e3f1e8; color: var(--good); } .sc-v.no { background: #f1f3f6; color: var(--muted); }
.sc-sel { font: 700 18px/1.15 var(--display); color: var(--navy); }
.sc-g { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: 10px; }
.sc-g::before { content: ""; grid-row: 1; grid-column: 1; height: 8px; background: #edf1f5; }
.sc-g i { grid-row: 1; grid-column: 1; height: 8px; position: static; background: var(--navy); }
.sc-g span { grid-row: 1; grid-column: 2; font: 700 14px var(--display); color: var(--navy); text-transform: uppercase; letter-spacing: .03em; white-space: nowrap; }
.sc-g i + span { mix-blend-mode: normal; }
.sc-n { display: grid; grid-template-columns: 1fr 1fr; border-top: 1px solid #edf0f3; padding-top: 8px; }
.sc-n small { display: block; font-size: 11px; color: var(--muted); } .sc-n b { font: 700 18px var(--display); }
.sc-q { font-size: 13px; color: var(--muted); border-top: 1px solid #edf0f3; padding-top: 8px; } .sc-q b { font: 700 17px var(--display); color: var(--fg); margin: 0 2px; }
.ph-hero.lu { grid-template-columns: minmax(0, 1.25fr) minmax(280px, 1fr); }
.lu-main { display: grid; align-content: start; background: #0e1a26; }
.lu-bar { display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; gap: 10px; padding: 10px 16px; background: var(--navy); color: #fff; }
.lu-t { display: flex; align-items: center; gap: 10px; min-width: 0; } .lu-t.a { justify-content: flex-end; text-align: right; }
.lu-t b { display: block; font: 700 19px/1.05 var(--display); text-transform: uppercase; } .lu-t small { color: var(--sky); font: 700 12px var(--display); }
.lu-c { display: grid; justify-items: center; gap: 2px; text-align: center; }
.lu-c > span { font: 700 10.5px var(--display); text-transform: uppercase; letter-spacing: .08em; color: var(--sky); }
.lu-c small { font-size: 11.5px; color: #c9d6e2; }
.lu-c .hsc { font: 700 34px/1 var(--display); } .lu-c .hsc i { font-style: normal; padding: 0 5px; color: var(--sky); }
.lu-c .hdr { font: 700 15px var(--display); } .lu-c .hdr small { display: none; }
.lu-h svg, .lu-h .st-svg { position: static; inset: auto; display: block; width: 100%; height: auto; }
.lu-n { font: 600 13px var(--body); letter-spacing: .01em; fill: #fff; paint-order: stroke; stroke: rgba(8,20,32,.6); stroke-width: 2.4px; stroke-linejoin: round; }
.lu-v { display: none; background: var(--surface); padding: 8px; }
.lu-src { margin: 0; padding: 6px 14px; font-size: 12px; color: #c9d6e2; background: #0e1a26; }
@media (max-width: 860px) { .ph-hero.lu { grid-template-columns: 1fr; } }
@media (max-width: 640px) { .lu-h:not(.lu-only) { display: none; } .lu-v { display: block; } .lu-t b { font-size: 14px; } .lu-t .cr { width: 30px; height: 30px; } .lu-c .hsc { font-size: 26px; } }
.b3 { padding: 12px 16px 10px; display: grid; gap: 8px; }
.b3-top { display: grid; grid-template-columns: 1fr auto 1fr; gap: 10px; align-items: end; }
.b3-l { display: flex; align-items: center; gap: 7px; min-width: 0; font-size: 13.5px; color: var(--muted); }
.b3-l:nth-child(2) { justify-content: center; } .b3-l:nth-child(3) { justify-content: flex-end; }
.b3-l span { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } .b3-l u { text-decoration: none; } .b3-s { display: none; }
@media (max-width: 600px) { .b3-top { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; align-items: start; }
  .b3-l, .b3-l:nth-child(2), .b3-l:nth-child(3) { flex-wrap: wrap; justify-content: center; gap: 2px 6px; text-align: center; }
  .b3-l span { order: -1; flex: 1 1 100%; font-size: 12px; } .b3-f { display: none; } .b3-s { display: inline; } .b3-l em { flex: 0 0 auto; } }
.b3-l b { font: 700 22px var(--display); color: var(--fg); } .b3-l.on b { color: var(--navy); } .b3-l.on span { color: var(--fg); font-weight: 500; }
.b3-l em { font: 700 10px var(--display); font-style: normal; text-transform: uppercase; letter-spacing: .05em; background: var(--navy); color: #fff; padding: 2px 6px; }
.b3-bar { display: flex; gap: 2px; height: 8px; } .b3-bar i { display: block; } .b3-bar .s0 { background: #8fa6bd; } .b3-bar .s1 { background: #c3ccd5; } .b3-bar .s2 { background: #8fa6bd; }
.b3-bar i.on { background: var(--navy); }
.b3-n { margin: 0; font-size: 12px; color: var(--muted); }
.pb-tiles div { padding: 7px 14px; } .pb-tiles b { font-size: 18px !important; }
/* ficha: cabecera «Estadio» (A, elegida el 10/12/2026): la foto del estadio del local con el césped en el centro y azul marino a los lados */
.fh { position: relative; color: #fff; background: var(--navy); border-bottom: 4px solid var(--ambar, #f0b23e); }
.fh.fh-h { margin-bottom: 22px; }
.fh-ph { position: absolute; inset: 0; overflow: hidden; background: var(--navy); }
.fh-ph:not(.ft)::before { content: ""; position: absolute; inset: 0; background: radial-gradient(90% 130% at 0% 0%, var(--cc, #1b3550), transparent 70%), radial-gradient(90% 130% at 100% 100%, var(--cc, #1b3550), transparent 70%); opacity: .4; }
.fh-ph.ft { background: #0a1420; }
.fh-ph.ft::before { content: ""; position: absolute; inset: 0; background-image: var(--ft); background-repeat: no-repeat; background-size: var(--bs, cover); background-position: var(--bp, center); }
.fh-ph::after { content: ""; position: absolute; inset: 0;
  background: linear-gradient(90deg, rgba(18,38,58,.94) 0%, rgba(18,38,58,.62) 26%, rgba(18,38,58,.18) 44%, rgba(18,38,58,.18) 56%, rgba(18,38,58,.62) 74%, rgba(18,38,58,.94) 100%),
              linear-gradient(180deg, rgba(18,38,58,.5) 0%, rgba(18,38,58,0) 22%, rgba(18,38,58,0) 48%, rgba(18,38,58,.9) 70%, #12263a 100%); }
.fh-in { position: relative; display: grid; gap: 14px; padding: 16px 24px 18px; }
.fh-top { display: flex; justify-content: space-between; align-items: center; gap: 8px 12px; flex-wrap: wrap; }
.fh-j { display: inline-block; background: var(--ambar, #f0b23e); color: var(--navy); font: 700 12px var(--display); letter-spacing: .1em; text-transform: uppercase; padding: 4px 10px; transform: skewX(-10deg); }
.fh-lu { display: inline-flex; align-items: center; gap: 6px; font: 500 13px var(--display); text-shadow: 0 1px 4px rgba(0,0,0,.8); }
.fh-ic { width: 18px; height: 18px; stroke: var(--ambar, #f0b23e); fill: none; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; flex: none; }
.fh-row { display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); align-items: center; gap: 18px; min-height: 150px; }
.fh-t { display: flex; align-items: center; gap: 16px; min-width: 0; } .fh-t.a { flex-direction: row-reverse; text-align: right; }
.fh-t > .cr { flex: none; filter: drop-shadow(0 6px 14px rgba(0,0,0,.55)); transition: transform .2s ease; } .fh-t > .cr:hover { transform: scale(1.08); }
.fh-tx { min-width: 0; display: grid; justify-items: start; } .fh-t.a .fh-tx { justify-items: end; }
.fh-n b { display: block; font-size: 36px !important; line-height: 1; text-shadow: 0 2px 10px rgba(0,0,0,.5); overflow-wrap: anywhere; }
.fh-ps { display: block; font: 500 13px var(--display); color: #c9d6e2; margin: 3px 0 6px; } .fh-ps em { font-style: normal; font-weight: 700; color: var(--ambar, #f0b23e); }
.fh .fm { display: inline-flex; gap: 3px; align-items: center; }
.fh .fm i { display: block; width: 11px; height: 11px; font-size: 0; color: transparent; }
.fh .fm i.fG { background: #3a9a63; } .fh .fm i.fE { background: #a3afbb; } .fh .fm i.fP { background: #c8473b; }
.fh .fm i.ult { width: 14px; height: 14px; box-shadow: 0 0 0 2px var(--navy), 0 0 0 3.5px #fff; }
.fh-gl { list-style: none; margin: 8px 0 0; padding: 0; display: grid; gap: 2px; font: 500 13px var(--display); color: #fff; text-shadow: 0 1px 4px rgba(0,0,0,.7); }
.fh-gl li { display: flex; align-items: center; gap: 6px; } .fh-t.a .fh-gl li { flex-direction: row-reverse; }
.fh-gl a.pl { color: #fff !important; font-weight: 700; padding: 0 3px; margin: 0 -3px; }
.fh a.pl:hover, .fh a.pl:focus-visible { background: rgba(255,255,255,.2) !important; box-shadow: 0 0 0 3px rgba(255,255,255,.2) !important; }
.fh-bal { width: 13px; height: 13px; fill: none; stroke: currentColor; stroke-width: 1.4; flex: none; } .fh-bal path { fill: currentColor; }
.fh-c { display: grid; justify-items: center; text-align: center; gap: 2px; padding: 8px 18px; }
.fh-c small { font: 500 14px var(--display); color: #fff; text-shadow: 0 1px 6px rgba(0,0,0,.8); max-width: 240px; }
@media (min-width: 761px) { .fh-c small { background: rgba(8,18,30,.66); padding: 3px 11px 4px; max-width: 320px; } }
.fh-c .mvs { font: 400 76px/1 var(--titular); letter-spacing: .02em; text-shadow: 0 4px 18px rgba(0,0,0,.6); }
.fh-c .hsc { font: 400 84px/1 var(--titular); display: flex; align-items: center; gap: 16px; text-shadow: 0 4px 18px rgba(0,0,0,.6); }
.fh-c .hsc i { display: block; width: 26px; height: 8px; background: var(--ambar, #f0b23e); transform: skewX(-20deg); font-size: 0; color: transparent; }
.fh-c .msc { font: 400 30px/1.1 var(--titular); text-transform: uppercase; text-shadow: 0 2px 10px rgba(0,0,0,.6); }
.fh-fin { font: 700 12px var(--display); letter-spacing: .14em; text-transform: uppercase; color: var(--navy); background: #fff; padding: 2px 9px; }
.fh-tz { display: block; margin-top: 3px; font: 600 11.5px var(--body) !important; color: #dfe7ee; text-shadow: 0 1px 6px rgba(0,0,0,.8); }
.fh-tz b { color: #fff; font-weight: 700; }
.fh-tv { display: inline-flex; align-items: center; gap: 5px; margin-top: 4px; font: 600 11.5px var(--body) !important; color: #dfe7ee; text-shadow: 0 1px 6px rgba(0,0,0,.8); }
.fh-tv svg { width: 13px; height: 13px; flex: none; } .fh-tv b { color: #f0b23e; font-weight: 700; letter-spacing: .02em; }
.fh-cd { font: 700 12px var(--display) !important; letter-spacing: .12em; text-transform: uppercase; color: var(--ambar, #f0b23e); margin-top: 4px; text-shadow: 0 1px 6px rgba(0,0,0,.8); }
.fh-bot { display: grid; grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr); gap: 12px 20px; align-items: end; }
.fh-bot.solo { grid-template-columns: minmax(0, 1fr); } .fh-bot.solo .fh-cx { justify-self: center; min-width: min(100%, 360px); }
.fh-nota { grid-column: 1 / -1; margin: 0 0 -6px; font: 500 12px var(--display); letter-spacing: .04em; color: #c9d6e2; }
.fh-p3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
.fh-p { background: #fff; color: var(--fg); padding: 8px 12px; display: grid; position: relative; min-width: 0; }
.fh-p.fav { background: #fcefd2; box-shadow: inset 0 3px 0 var(--ambar, #f0b23e); }
.fh-p.real { box-shadow: inset 0 3px 0 var(--navy); }
.fh-p > span { display: flex; align-items: center; gap: 6px; font: 500 12.5px var(--display); color: #4a5866; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.fh-p > span .cr { flex: none; }
.fh-p b { font: 400 30px/1.05 var(--titular); color: var(--navy); } .fh-p b small { font: 700 15px var(--display); margin-left: 2px; }
.fh-p em { position: absolute; top: 8px; right: 8px; font: 700 10px var(--display); font-style: normal; letter-spacing: .08em; text-transform: uppercase; background: var(--navy); color: #fff; padding: 2px 6px; }
.fh-cx { display: grid; grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr); background: rgba(10,24,38,.78); backdrop-filter: blur(4px); }
.fh-cx > div { display: flex; align-items: center; gap: 10px; padding: 10px 12px; min-width: 0; border-left: 1px solid rgba(255,255,255,.12); }
.fh-cx > div:first-child { border-left: 0; } .fh-cx > div > span { min-width: 0; }
.fh-cx b { display: block; font: 400 19px/1.05 var(--titular); color: #fff; overflow-wrap: anywhere; } .fh-cx small { display: block; font: 500 12px var(--display); color: #c9d6e2; }
.fh-cx .fe-ic { width: 24px; height: 24px; }
.fh > .fe-st-btn { position: absolute; right: 24px; bottom: -4px; transform: translateY(50%) skewX(-8deg); z-index: 2; animation: none; }
.fh > .fe-st-btn:hover { transform: translateY(calc(50% - 2px)) skewX(-8deg); }
@media (max-width: 860px) { .fh-ph.ft::before { background-size: var(--bsm, cover); background-position: var(--bpm, center); } }
@media (max-width: 640px) {
  .fh-in { padding: 12px 14px 14px; gap: 10px; } .fh-lu { font-size: 12px; }
  .fh-row { gap: 6px; min-height: 0; align-items: start; }
  .fh-t, .fh-t.a { flex-direction: column; text-align: center; gap: 6px; } .fh-tx, .fh-t.a .fh-tx { justify-items: center; }
  .fh-t > .cr { --s: 64px !important; } .fh-n b { font-size: 22px !important; } .fh-co { display: none !important; } .fh-ps { margin: 2px 0 4px; font-size: 12px; }
  .fh-c { padding: 14px 0 0; } .fh-c .mvs { font-size: 46px; } .fh-c .hsc { font-size: 52px; gap: 8px; } .fh-c .hsc i { width: 16px; height: 6px; }
  .fh-c .msc { font-size: 20px; } .fh-c small { font-size: 12px; max-width: 110px; }
  .fh-cd { max-width: 112px; font-size: 10.5px !important; letter-spacing: .06em; line-height: 1.25; }
  .fh-gl { font-size: 11.5px; justify-items: center; } .fh-gl li, .fh-t.a .fh-gl li { display: block; text-align: center; line-height: 1.3; }
  .fh-gl .fh-bal { display: inline-block; vertical-align: -2px; margin-right: 4px; width: 11px; height: 11px; }
  .fh-bot { grid-template-columns: minmax(0, 1fr); }
  .fh-p { padding: 6px 8px; } .fh-p b { font-size: 24px; } .fh-p > span { font-size: 11.5px; } .fh-p > span .cr { display: none; }
  .fh-p em { position: static; justify-self: start; margin-top: 2px; }
  .fh-cx > div { flex-direction: column; text-align: center; gap: 4px; padding: 8px 6px; }
  .fh-cx b { font-size: 15px; } .fh-cx small { font-size: 11px; } .fh-cx .fe-ic { width: 20px; height: 20px; }
  .fh > .fe-st-btn { right: 14px; } }
/* tableta y ventana estrecha (641-1100 px): el contexto baja a su fila y, hasta 900, nombre corto (revisión del 17/12/2026:
   «FC BARCEL/ONA» y la franja en columnas de una letra) */
@media (min-width: 641px) and (max-width: 1100px) { .fh-bot { grid-template-columns: minmax(0, 1fr); } .fh-n b { font-size: 30px !important; overflow-wrap: normal; } }
@media (min-width: 641px) and (max-width: 900px) { .fh .nm-of { display: none; } .fh .nm-ct { display: inline; } .fh-t > .cr { --s: 78px !important; } }
.fr-grid { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 14px; align-items: start; }
.fr-r { display: grid; gap: 14px; }
.lu-card { padding-bottom: 10px; } .lu-card .lu-h { background: transparent; }
/* jornadas por confirmar (14/12/2026): hora en pequeño, «vs» en medio y fichas con lo que ya sabemos */
html body .fxs > .fx .tm.pc { font: 600 10.5px/1.15 var(--display); text-transform: uppercase; letter-spacing: .04em; color: var(--muted); text-align: center; }
html body .fxs > .fx .tm.pc small { display: block; font: inherit; color: inherit; }
.fxs > .fx .ox.vs { font: 400 15px var(--titular, var(--display)); color: #5f6b78; letter-spacing: .05em; text-transform: uppercase; }
html body .fxs > .fx .ox.vs, .ox.vs { display: flex; justify-content: center; align-items: center; }   /* 14/12/2026: el «vs» iba en la primera casilla de la rejilla del 1 X 2 */
.fut-n { margin: 14px 2px; padding: 10px 14px; background: #fff; box-shadow: inset 3px 0 0 #f0b23e, 0 1px 3px rgba(18,38,58,.08); font: 500 14px var(--display); color: #12263a; }
.fut-g { display: grid; grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr); gap: 16px; align-items: start; margin-bottom: 14px; }
.fut-g > div { display: grid; gap: 16px; min-width: 0; } .fut-g .panel { margin: 0; }
.fid { display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; gap: 10px; padding: 8px 6px; text-decoration: none; color: #12263a; border-radius: 4px; transition: background .2s; }
.fid:hover { background: #eef2f6; text-decoration: none; }
.fid-e { display: flex; align-items: center; gap: 8px; justify-content: flex-end; font: 400 19px var(--titular); text-transform: uppercase; min-width: 0; }
.fid-e b { font-weight: 400; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .fid-v { justify-content: flex-start; }
.fid-m { display: flex; align-items: center; gap: 8px; background: #12263a; color: #fff; padding: 4px 12px; font: 400 24px var(--titular); }
.fid-m i { width: 10px; height: 3px; background: #f0b23e; }
.fid-p { grid-column: 1 / -1; text-align: center; font: 600 11px var(--display); letter-spacing: .06em; text-transform: uppercase; color: #5a6b7c; }
.fid-p u { text-decoration: none; color: #12263a; box-shadow: inset 0 -2px 0 #f0b23e; }
@media (max-width: 860px) { .fut-g { grid-template-columns: 1fr; } }
.fl-h { display: flex; justify-content: space-between; align-items: center; margin: 2px 0 8px; font: 400 19px var(--titular, var(--display)); color: #12263a; text-transform: uppercase; }
.fl-h > span, .fl-h > a { display: flex; align-items: center; gap: 8px; } .fl-h > a { color: inherit; text-decoration: none; }
.fl-r { display: grid; grid-template-columns: minmax(0,1fr) auto minmax(0,1fr); gap: 10px; align-items: center; padding: 8px 0; border-top: 1px solid var(--line, #eef1f5); }
.fl-r > small { font: 600 10.5px var(--etiqueta, var(--display)); letter-spacing: .06em; text-transform: uppercase; color: var(--muted); text-align: center; max-width: 150px; }
.fl-r > span { font: 600 15px var(--display); color: #12263a; font-variant-numeric: tabular-nums; } .fl-r > span.l { text-align: left; } .fl-r > span.r { text-align: right; }
.fl-r > span small { font-weight: 400; color: var(--muted); font-size: 12px; }
.fl-r > span.gana { box-shadow: inset 0 -3px 0 #f0b23e; justify-self: start; } .fl-r > span.r.gana { justify-self: end; }
.fl-fm .fm { display: inline-flex; } .fl-fm > span.r { display: flex; justify-content: flex-end; }
.fut-ida p { margin: 0; }
/* incidencias en el once (14/12/2026): tarjetas, cambio con el minuto y goles */
.lu-ta { fill: #f5c400; stroke: rgba(0,0,0,.55); stroke-width: .8; }
.lu-nt rect { stroke: rgba(255,255,255,.85); stroke-width: .8; } .lu-nt text { fill: #fff; font: 700 7.5px 'Libre Franklin', system-ui, sans-serif; } .lu-nt.hi rect { fill: #1b7f45; } .lu-nt.md rect { fill: #33415c; } .lu-nt.lo rect { fill: #b3261e; }   /* W7: la nota de cada jugador (18/12/2026) */ .lu-tr { fill: #d7261e; stroke: rgba(0,0,0,.55); stroke-width: .8; }
.lu-sb circle { fill: #fff; stroke: rgba(0,0,0,.5); stroke-width: .8; } .lu-sb path { fill: none; stroke: #d7261e; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
.lu-mn { font: 700 10.5px var(--display); fill: #fff; paint-order: stroke; stroke: rgba(0,0,0,.6); stroke-width: 2.5px; }
.pitch .lu-mn { font-size: 9.5px; }
.lu-gl circle { fill: #fff; stroke: #12263a; stroke-width: 1; } .lu-gl path { fill: #12263a; } .lu-gl.pp circle { stroke: #d7261e; } .lu-gl.pp path { fill: #d7261e; }
.lu-cb { margin: 6px 14px 4px; padding-top: 12px; border-top: 1px solid var(--line, #e3e8ee); }
.lu-cb-t { margin: 0 0 8px; font: 700 11px var(--etiqueta, var(--display)); letter-spacing: .08em; text-transform: uppercase; color: var(--muted); }
.lu-cb-c { display: grid; grid-template-columns: 1fr 1fr; gap: 6px 22px; }
.lu-cb h4 { display: flex; align-items: center; gap: 6px; margin: 0 0 4px; font: 600 13px var(--display); color: #12263a; }
.lu-cb ul { list-style: none; margin: 0; padding: 0; }
.lu-cb li { display: grid; grid-template-columns: 34px minmax(0,1fr) minmax(0,1fr); gap: 8px; align-items: center; padding: 5px 0; border-bottom: 1px solid var(--line, #eef1f5); font: 400 13px var(--display); text-align: left; }
.lu-cb li > b { font: 400 15px var(--titular, var(--display)); color: #12263a; font-variant-numeric: tabular-nums; }
.lu-cb li span { display: flex; align-items: center; gap: 5px; min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.lu-cb li em { font-style: normal; font-size: 10px; } .lu-cb .in em { color: #1e7a3c; } .lu-cb .out em { color: #d7261e; } .lu-cb .out { color: var(--muted); }
.lu-cb i.lu-ta, .lu-cb i.lu-tr { flex: none; display: inline-block; width: 8px; height: 11px; border-radius: 1.5px; background: #f5c400; box-shadow: 0 0 0 .5px rgba(0,0,0,.4); }
.lu-cb i.lu-tr { background: #d7261e; }
.lu-cb i.lu-nb { flex: none; font: 700 10.5px var(--display); font-style: normal; color: #fff; padding: 1px 5px; border-radius: 8px; background: #33415c; } .lu-cb i.lu-nb.hi { background: #1b7f45; } .lu-cb i.lu-nb.lo { background: #b3261e; }
.lu-cb i.lu-g { flex: none; display: inline-block; width: 11px; height: 11px; border-radius: 50% !important; background: radial-gradient(circle, #12263a 0 2.2px, #fff 2.6px) !important; box-shadow: inset 0 0 0 1.5px #12263a; }
@media (max-width: 640px) { .lu-cb-c { grid-template-columns: 1fr; } .lu-cb { margin-inline: 4px; } }
.lu-cap { margin: 6px 0 0; font-size: 12.5px; color: var(--muted); text-align: center; }
.lu-n { font-size: 15px !important; } .lu-n.sm { font-size: 12.5px !important; }
.plan p { margin: 0 0 8px; font-size: 14.5px; line-height: 1.5; color: var(--fg); }
.fr-l { display: grid; gap: 14px; }
.dcol .fgrid { grid-template-columns: 1fr !important; gap: 12px; }
.ftab > .panel .fgrid { grid-template-columns: 1fr 1fr; gap: 28px; }
.ftab > .panel .flist.h2h { max-width: 560px; }
@media (max-width: 760px) { .ftab > .panel .fgrid { grid-template-columns: 1fr; } }
.pl-k { margin: 0 0 8px; padding-left: 18px; font-size: 14px; line-height: 1.45; } .pl-k li { margin-bottom: 4px; }
.pl-b { font-size: 13.5px; color: var(--muted); }
.go-tab { border: 0; background: none; padding: 0; font: 700 13px var(--display); text-transform: uppercase; letter-spacing: .03em; color: var(--accent); cursor: pointer; }
.go-tab:hover { text-decoration: underline; }
.llegan .f2 li { font-size: 13.5px; }
.claves .pb { border: 0; } .claves .pb-tiles { border-top: 0; grid-template-columns: repeat(3, 1fr); } .claves .pb-tiles div { border-bottom: 1px solid var(--line); }
.claves .pb-tiles div:last-child:nth-child(3n+2) { grid-column: span 2; }
.claves .pb-foot { display: grid; gap: 4px; }
.fm-last { margin: 8px 0 0; font-size: 13.5px; }
footer, footer p, footer .note { max-width: none !important; }
@media (max-width: 960px) { .fr-grid { grid-template-columns: 1fr; } }
.np { background: var(--surface); border: 1px solid var(--line); border-top: 4px solid var(--navy); padding: 16px 20px 12px; margin-top: 18px !important; }
.np-kick { font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .08em; color: var(--accent); }
.np h3 { margin: 4px 0 6px; font: 700 clamp(24px, 3vw, 32px)/1.05 var(--display); color: var(--navy); text-transform: none; letter-spacing: -.01em; }
.np-lead { margin: 0 0 14px; font: 400 16px/1.5 var(--lectura); color: #2a3540; max-width: 68ch; }
.np-box { display: grid; grid-template-columns: repeat(auto-fit, minmax(110px, 1fr)); border-top: 1px solid var(--navy); border-bottom: 1px solid var(--navy); }
.np-box div { padding: 10px 12px; display: grid; gap: 1px; } .np-box div + div { border-left: 1px solid var(--line); }
.np-box b { font: 700 34px/1 var(--display); color: var(--navy); } .np-box b small { font-size: 18px; color: var(--muted); }
.np-box span { font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .05em; } .np-box em { font-style: normal; font-size: 12px; color: var(--muted); }
.np-sor { margin-top: 12px; } .np-sor h4 { margin: 0 0 4px; font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--muted); }
.np-sor ul { list-style: none; margin: 0; padding: 0; } .np-sor li { display: flex; justify-content: space-between; padding: 5px 0; border-bottom: 1px dotted var(--line-2); font-size: 14px; }
.np-sor li span { font: 700 14px var(--display); color: var(--bad); }
.np-foot { margin: 10px 0 0; font-size: 11.5px; color: var(--muted); }
.stadium { cursor: pointer; }
.hero .foot a.hl { color: #fff; text-decoration: none; position: relative; z-index: 4; }
.hero .foot a.hl span { color: var(--sky); font-weight: 700; white-space: nowrap; margin-left: 4px; }
.hero .foot a.hl:hover { text-decoration: underline; text-decoration-color: var(--sky); }
.fnav { display: flex; gap: 0; border-bottom: 2px solid var(--navy); overflow-x: auto; scrollbar-width: none; margin-top: -14px; background: var(--surface);
  position: sticky; top: var(--ab-h, 0px); z-index: 15; transition: box-shadow .2s; }
.fnav.stuck { box-shadow: 0 10px 18px -14px rgba(18,38,58,.6); }
.fmini { display: none; align-items: center; gap: 8px; padding: 0 16px 0 12px; margin-right: 4px; border-right: 1px solid var(--line); white-space: nowrap; flex: none; }
.fnav.stuck .fmini { display: flex; animation: fmini-in .22s ease; }
@keyframes fmini-in { from { opacity: 0; transform: translateY(-4px); } to { opacity: 1; transform: none; } }
.fmini .cr, .fmini .crx { width: 24px !important; height: 24px !important; --s: 24px; filter: none; }
.fmini b { font: 700 13.5px var(--display); text-transform: uppercase; letter-spacing: .02em; color: var(--navy); }
.fmini em { font: 700 13px var(--display); font-style: normal; color: var(--navy); background: var(--surface-2, #f1f4f8); padding: 3px 7px; }
@media (max-width: 640px) { .fmini { padding: 0 10px 0 8px; gap: 6px; } .fmini b { display: none; } }
@media (prefers-reduced-motion: reduce) { .fnav.stuck .fmini { animation: none; } }
.fnav button { font: 700 13.5px var(--display); text-transform: uppercase; letter-spacing: .03em; color: var(--muted); background: none; border: 0;
  padding: 12px 16px; cursor: pointer; white-space: nowrap; border-bottom: 3px solid transparent; margin-bottom: -2px; }
.fnav button[aria-selected="true"] { color: var(--navy); border-bottom-color: var(--accent); }
.fnav button:hover { color: var(--navy); }
.ftab { display: grid; gap: 14px; }
.pb { background: var(--surface); border: 1px solid var(--line); }
.pb-1x2 { display: grid; grid-template-columns: 1fr 1fr 1fr; }
.pb-o { display: grid; justify-items: center; gap: 2px; padding: 16px 8px; text-align: center; }
.pb-o + .pb-o { border-left: 1px solid var(--line); }
.pb-o span { font: 700 12px var(--display); color: var(--muted); } .pb-o b { font: 700 40px/1 var(--display); color: var(--navy); }
.pb-o small { font-size: 12.5px; color: var(--muted); } .pb-o .cr { margin-bottom: 4px; }
.pb-o.on { background: var(--navy); } .pb-o.on b, .pb-o.on small, .pb-o.on span { color: #fff; } .pb-o.on .cr { filter: drop-shadow(0 0 3px rgba(255,255,255,.5)); }
.pb-tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); border-top: 1px solid var(--line); }
.pb-tiles div { padding: 10px 14px; display: grid; gap: 2px; border-right: 1px solid var(--line); }
.pb-tiles span { font-size: 11.5px; color: var(--muted); text-transform: uppercase; letter-spacing: .03em; } .pb-tiles b { font: 700 22px var(--display); color: var(--fg); }
.pb-foot { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 6px 16px; padding: 9px 14px; border-top: 1px solid var(--line); font-size: 12.5px; color: var(--muted); }
.pb-foot b { color: var(--fg); }
.pb-pick { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 16px; margin-top: 12px; padding: 10px 0 10px 14px; border-left: 4px solid #f0b23e; background: none; }
.pb-pick .pb-pt { min-width: 0; flex: 1 1 220px; }
.pb-pick .pb-pt span { display: block; font: 700 10.5px 'Roboto Condensed', var(--display), sans-serif; text-transform: uppercase; letter-spacing: .1em; color: var(--muted); }
.pb-pick .pb-pt b { display: block; font: 400 22px/1.15 'Anton', var(--titular, sans-serif); letter-spacing: .01em; color: #12263a; }
.pb-pick .pb-go { min-height: 44px; padding: 0 10px; font: 700 12px 'Roboto Condensed', var(--display), sans-serif; letter-spacing: .08em; text-transform: uppercase; color: #12263a; border-bottom: 2px solid #f0b23e; }
.pb-pick .pb-go:hover { text-decoration: none; background: #f6f1e6; }
.pp-panel:empty { display: none; }
@media (max-width: 960px) { .pb-o b { font-size: 28px; } .fnav { margin-top: -6px; } }
.jh .jnav { margin-left: auto; }
.ad { display: grid; gap: 22px; }
.ab-list { background: var(--surface); border: 1px solid var(--line); }
.ab-r { display: grid; grid-template-columns: minmax(0, 1.2fr) minmax(0, 1.4fr) 60px 80px; gap: 12px; align-items: center; padding: 10px 14px; color: var(--fg); text-decoration: none; }
.ab-r + .ab-r { border-top: 1px solid var(--line); } .ab-r:hover { background: var(--surface-2); }
.ab-m { display: flex; align-items: center; gap: 6px; font: 700 14.5px var(--display); min-width: 0; } .ab-s { font-size: 14px; }
.ab-p { font: 700 18px var(--display); color: var(--good); text-align: right; } .ab-o { font-size: 12.5px; color: var(--muted); text-align: right; }
.ab-cs { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 12px; }
.ab-c { background: var(--surface); border: 1px solid var(--line); border-top: 4px solid var(--navy); }
.ab-ch { display: grid; grid-template-columns: 1fr auto; padding: 10px 14px; border-bottom: 1px solid var(--line); }
.ab-ch span { font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--muted); }
.ab-ch b { grid-row: span 2; font: 700 28px var(--display); color: var(--navy); align-self: center; } .ab-ch em { font-style: normal; font-size: 12.5px; color: var(--muted); }
.ab-c ul { list-style: none; margin: 0; padding: 4px 14px 10px; } .ab-c li { display: grid; grid-template-columns: 1fr auto; padding: 6px 0; border-bottom: 1px dotted var(--line-2); }
.ab-c li b { font-weight: 600; font-size: 13.5px; } .ab-c li span { grid-column: 1; font-size: 12px; color: var(--muted); } .ab-c li em { grid-row: 1 / 3; grid-column: 2; align-self: center; font: 700 15px var(--display); font-style: normal; color: var(--good); }
@media (max-width: 760px) { .ab-r { grid-template-columns: 1fr auto; } .ab-s { grid-column: 1; } .ab-o { grid-column: 2; } }
.jside { display: grid; gap: 14px; }
.ldr ol { list-style: none; margin: 0; padding: 4px 0; }
.ldr li { display: grid; grid-template-columns: 20px 18px minmax(0, 1fr) auto; gap: 8px; align-items: center; padding: 5px 12px; font-size: 13.5px; border-bottom: 1px solid #edf0f3; }
.ldr li:last-child { border-bottom: 0; }
.ldr li .n { color: var(--muted); font-size: 12px; } .ldr li b { font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.ldr li em { font: 700 15px var(--display); font-style: normal; color: var(--navy); }
.ldr li:first-child em { font-size: 18px; }
.cl-hoy { font-style: normal; }
.box h4 span { float: right; font-weight: 500; color: var(--navy-ink); text-transform: none; letter-spacing: 0; font-size: 12px; }
.ldr .rachas li { grid-template-columns: 78px 18px minmax(0, 1fr) auto; }
.ldr .rk { font: 700 10.5px var(--display); text-transform: uppercase; letter-spacing: .03em; padding: 2px 5px; text-align: center; }
.ldr .rk.up { background: #e3f1e8; color: var(--good); } .ldr .rk.dn { background: #fbe9e7; color: var(--bad); }
.qi { margin: 0 0 8px; background: var(--surface); border: 1px solid var(--line); }
.qi summary { display: flex; justify-content: space-between; gap: 10px; align-items: center; padding: 10px 14px; cursor: pointer; font: 700 14px var(--display); }
.qi-t { display: inline-flex; gap: 10px; align-items: baseline; } .qi-t b { font-size: 18px; color: var(--navy); } .qi-t small { font: 500 12px var(--sans, inherit); color: var(--muted); }
.qi-l { list-style: none; margin: 0; padding: 0 0 6px; }
.qi-l li { display: grid; grid-template-columns: 30px minmax(0, 1fr) 70px 64px; gap: 8px; align-items: center; padding: 5px 14px; border-top: 1px solid var(--line); border-left: 4px solid transparent; font-size: 13px; }
.qi-l li.ok { border-left-color: var(--good); } .qi-l li.ko { border-left-color: var(--bad); }
.qi-n { font: 700 12px var(--display); color: var(--muted); }
.qi-m { display: flex; align-items: center; gap: 6px; min-width: 0; } .qi-m b { font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.qi-g { font: 700 13px var(--display); padding: 1px 6px; background: rgba(0,0,0,.06); border-radius: 3px; flex: none; }
.qi-s { display: inline-flex; gap: 2px; } .qi-s i { display: inline-grid; place-items: center; min-width: 20px; height: 20px; font: 700 12px var(--display); font-style: normal; border: 1px solid var(--line); color: var(--muted); }
.qi-s i.on { background: var(--navy); border-color: var(--navy); color: #fff; } .qi-l li.ko .qi-s i { color: var(--bad); border-color: rgba(200,60,50,.35); }
.qi-s i.pl { padding: 0 4px; } .qi-r { font: 700 12px var(--display); color: var(--muted); text-align: right; }
@media (max-width: 760px) { .qi-l li { grid-template-columns: 26px minmax(0, 1fr) auto; } .qi-r { display: none; } .qi-m b { max-width: 34vw; } }
.rcs .rc { padding: 8px 12px 6px; border-bottom: 1px solid var(--line); border-left: 4px solid var(--good); }
.rcs .rc.dn { border-left-color: var(--bad); } .rcs .rc:last-child { border-bottom: 0; }
.rcs h5 { margin: 0 0 4px; font: 700 11px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--good); }
.rcs .rc.dn h5 { color: var(--bad); } .rcs h5 small { margin-left: 6px; font-weight: 500; text-transform: none; letter-spacing: 0; color: var(--muted); }
.rc-t { display: grid; grid-template-columns: 24px minmax(0, 1fr) auto 26px; gap: 8px; align-items: center; padding: 4px 0; color: var(--fg); text-decoration: none; border-radius: 4px; transition: background .15s; }
.rc-t:hover { background: rgba(0,0,0,.04); }
.rc-t b { font: 600 14.5px var(--body); color: #12263a; text-transform: none; letter-spacing: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.rc-t em { font: 700 18px/1 var(--display); font-style: normal; color: var(--navy); text-align: right; }
.rc-t:first-of-type em { font-size: 22px; }
.rc-c { display: inline-flex; gap: 2px; } .rc-c i { width: 7px; height: 16px; border-radius: 2px; }
.rc-c i.fG { background: var(--good); } .rc-c i.fE { background: #9aa6b2; } .rc-c i.fP { background: var(--bad); }
a.en-a { color: inherit; text-decoration: none; }
.fx-extra { display: grid; grid-template-columns: 1fr 1fr; background: var(--navy); color: #fff; font-size: 13.5px; }
.fx-extra > div { padding: 10px 14px; } .fx-extra > div + div { border-left: 1px solid rgba(255,255,255,.15); }
.fx-extra small { display: block; font: 700 10.5px var(--display); text-transform: uppercase; letter-spacing: .06em; color: var(--sky); margin-bottom: 2px; }
.fx-extra a.hl { color: #fff; text-decoration: none; } .fx-extra a.hl span { color: var(--sky); font-weight: 700; margin-left: 4px; white-space: nowrap; }
.tl { list-style: none; margin: 0; padding: 0; display: grid; gap: 4px; }
.tl li { display: grid; grid-template-columns: 44px 24px 1fr; align-items: center; padding: 6px 8px; font-size: 14px; border-bottom: 1px solid #edf0f3; }
.tl li.a { grid-template-columns: 1fr 24px 44px; text-align: right; } .tl li.a .mn { order: 3; } .tl li.a .ic { order: 2; } .tl li.a b { order: 1; }
.tl .mn { font: 700 14px var(--display); color: var(--navy); } .tl b { font-weight: 500; }
.xis { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; } .xi { margin: 0; padding-left: 20px; font-size: 13.5px; display: grid; gap: 3px; }
@media (max-width: 760px) { .fx-extra { grid-template-columns: 1fr; } .fx-extra > div + div { border-left: 0; border-top: 1px solid rgba(255,255,255,.15); } }
.lead2 { margin: 0; font: 400 15.5px/1.55 var(--lectura); color: #2a3540; max-width: 72ch; }
.big4 { background: var(--surface); }
.big4 b.pos, td.pos { color: var(--good); } .big4 b.neg, td.neg { color: var(--bad); }
.dot { display: inline-block; width: 10px; height: 10px; margin-right: 7px; vertical-align: 0; }
.lchart { margin: 0; background: var(--surface); border: 1px solid var(--line); padding: 12px 14px; }
.lchart svg { width: 100%; height: auto; display: block; }
.lc-box { position: relative; }
.lc-m { display: none; } @media (max-width: 640px) { .lc-d { display: none; } .lc-m { display: block; } }
.lc-cr { position: absolute; transform: translate(0, -50%); display: inline-flex; width: 3.2%; min-width: 16px; }
.lc-cr .cr { width: 100% !important; height: auto !important; aspect-ratio: 1; }
.lc-esc figcaption .cr { margin-right: 4px; vertical-align: -3px; }
.lchart svg text { fill: var(--muted); font: 12px var(--body); }
.lchart .g { stroke: #e3e7ec; stroke-width: 1; } .lchart .z { stroke: var(--fg); stroke-width: 1.2; stroke-dasharray: 4 3; }
.lchart figcaption { display: flex; flex-wrap: wrap; gap: 6px 16px; font-size: 13px; color: var(--muted); margin-top: 6px; }
.lchart figcaption i { display: inline-block; width: 16px; height: 3px; margin-right: 6px; vertical-align: 3px; }
.exp { margin: 0; padding: 0; list-style: none; display: grid; gap: 6px; font-size: 14.5px; }
.jbars td { vertical-align: middle; min-width: 120px; } .jbars small { font-size: 11.5px; color: var(--muted); }
.mb { position: relative; height: 8px; background: #e6eaee; margin-bottom: 3px; } .mb span { position: absolute; left: 0; top: 0; bottom: 0; background: var(--navy); }
.mb.up span { background: var(--good); } .mb.down span { background: var(--bad); } .mb em { position: absolute; top: -4px; bottom: -4px; width: 2px; background: var(--fg); }
.cal { display: grid; gap: 10px; background: var(--surface); border: 1px solid var(--line); padding: 14px 16px; }
.cal-r { display: grid; grid-template-columns: 90px 1fr 50px 70px; gap: 12px; align-items: center; font-size: 13.5px; }
.cal-b { position: relative; height: 14px; background: #e6eaee; } .cal-b i { position: absolute; left: 0; top: 0; bottom: 0; background: var(--navy); }
.cal-b em { position: absolute; top: -4px; bottom: -4px; width: 2px; background: var(--bad); } .cal-r b { font: 700 16px var(--display); } .cal-r small { color: var(--muted); }
.hbars { background: var(--surface); border: 1px solid var(--line); padding: 12px 16px; display: grid; gap: 8px; }
.hb { display: grid; grid-template-columns: minmax(120px, 220px) 1fr 44px; gap: 12px; align-items: center; font-size: 13.5px; }
.hb-b { position: relative; height: 14px; background: #e6eaee; } .hb-b i { position: absolute; left: 0; top: 0; bottom: 0; background: var(--navy); }
.hb-b em { position: absolute; top: -4px; bottom: -4px; width: 2px; background: var(--bad); } .hb b { font: 700 15px var(--display); text-align: right; }
.calp svg { max-width: 460px; margin: 0 auto; display: block; }
.proj td { font-size: 14px; } .proj td.n { color: var(--muted); width: 30px; } .proj td.tn { text-align: left; display: flex; align-items: center; gap: 8px; }
.proj td.pc { text-align: center; font: 700 14px var(--display); width: 90px; }
.proj td.pc.c { background: rgba(31,78,134,var(--a)); color: #fff; } .proj td.pc.t { background: rgba(95,179,201,var(--a)); color: #0e2a36; }
.proj td.pc.d { background: rgba(192,57,43,var(--a)); color: #fff; }
.tgrid { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 14px; }
.proj td.pc.lt { color: var(--fg); }
@media (max-width: 640px) { .proj th:nth-child(3), .proj td:nth-child(3) { display: none; } .proj { table-layout: fixed; width: 100%; } .proj th, .proj td { padding: 6px 2px; } .proj th { white-space: normal; font-size: 9px; line-height: 1.15; letter-spacing: 0; }
  .proj th:nth-child(1) { width: 22px; } .proj th:nth-child(2) { width: auto; } .proj th:nth-child(4) { width: 12.5%; } .proj th:nth-child(n+5) { width: 16%; }
  .proj td { font-size: 13px; } .proj td.n { width: 20px; } .proj td.pc { width: auto; font-size: 12.5px; } .proj td.tn { gap: 5px; } .proj td.tn span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; } .proj td.tn { min-width: 0; overflow: hidden; } }
.facts2 .f2 { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
.facts2 h4 { margin: 0 0 6px; display: flex; align-items: center; gap: 8px; font: 700 15px var(--display); text-transform: uppercase; color: var(--navy); } .facts2 h4 a { display: inline-flex; align-items: center; gap: 8px; color: inherit; text-decoration: none; }
.facts2 ul { margin: 0; padding: 0; list-style: none; display: grid; gap: 6px; }
.facts2 li { font-size: 14px; padding-left: 12px; border-left: 3px solid var(--accent); line-height: 1.35; }
.press ul { list-style: none; margin: 0; padding: 0; display: grid; gap: 10px; }
.press li { display: grid; grid-template-columns: 22px 1fr; gap: 10px; align-items: start; font-size: 14px; line-height: 1.35; }
.press li a { color: var(--fg); text-decoration: none; font-weight: 500; } .press li a:hover { color: var(--accent); text-decoration: underline; }
.press small { display: block; color: var(--muted); font-size: 12px; margin-top: 2px; }
.press2 .pr2 { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; align-items: start; } .press2 .pr2 ul { min-width: 0; }
@media (max-width: 760px) { .press2 .pr2 { grid-template-columns: 1fr; gap: 10px; } }
.surp { background: var(--surface); border: 1px solid var(--line); border-left: 6px solid var(--bad); padding: 14px 18px; }
.surp h3 { margin: 0 0 8px; font: 700 18px var(--display); text-transform: uppercase; color: var(--bad); letter-spacing: .02em; }
.surp ul { list-style: none; margin: 0; padding: 0; display: grid; gap: 8px; }
.surp li { font: 400 16.5px/1.5 var(--lectura); color: var(--fg); padding-left: 16px; position: relative; }
.surp li::before { content: ""; position: absolute; left: 0; top: .6em; width: 6px; height: 6px; background: var(--ambar, #f0b23e); }
.pb-o.real { background: var(--navy); } .pb-o.real b, .pb-o.real small, .pb-o.real span { color: #fff; }
.pb-o i { font: 700 10.5px var(--display); font-style: normal; text-transform: uppercase; letter-spacing: .05em; color: var(--sky); margin-top: 4px; }
@media (max-width: 760px) { .facts2 .f2 { grid-template-columns: 1fr; } }

/* ===================== Sistema común: una sola tipografía y los mismos tamaños en todo el proyecto =====================
   Títulos y cifras: Roboto Condensed (--display). Todo el texto corrido: Roboto (--body). Sin serifas ni monoespaciadas. */
body, button, input, select, textarea { font-family: var(--body); }
.lead2, .np-lead, .surp li, .plan p, .an-p, .cronica p, .an-ul li, .pl-k li, .panel p:not(.note):not(.lu-cap):not(.b3-n):not(.pl-b):not(.fm-last):not(.verdict) {
  font-size: 14.5px; line-height: 1.55; color: var(--fg) !important; }   /* letra y tamaño de lo que se lee: tema.py («Prensa», 13/12/2026) */
.lead2, .np-lead { max-width: 75ch; }
.note, .lu-cap, .b3-n, .pl-b, .nd { font-family: var(--body); }
.note { font-size: 12.5px; color: var(--muted); }
.surp li { font-size: 15px !important; }
.flist .fd, .flist .fs, .eyebrow { font-family: var(--display); }
/* títulos de panel: siempre igual */
.panel h3, .detail .panel h3, .box h4 { font: 700 12.5px var(--display) !important; text-transform: uppercase; letter-spacing: .06em; }
.panel h3, .detail .panel h3 { color: var(--muted); margin: 0 0 10px; }
.an-h { font: 700 11.5px var(--display); text-transform: uppercase; letter-spacing: .06em; color: var(--muted); margin: 14px 0 6px; }
.sub-h h2, .st-sec h2 { font: 700 20px var(--display) !important; text-transform: uppercase; color: var(--navy); letter-spacing: .01em; }
/* lo más seguro dentro de «Claves»: en vertical, sin cortar el texto */
.claves .pb-pick { text-align: left; }
/* prepartido: discreto, una línea */
.pp-panel { padding: 10px 14px !important; }
.pp-panel .pp { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 14px; }
.pp-panel .pp-btn { width: auto !important; padding: 7px 14px !important; font-size: 12.5px !important; }
.pp-panel .pp-msg { font-size: 12px; color: var(--muted); }
/* mercados de jugador y lista de pronósticos: legibles y compactos */
.plist { font-size: 13px; } .plist li { align-items: baseline; }
.plist .num { display: grid; justify-items: end; white-space: nowrap; } .plist .num b { font: 700 14px var(--display); } .plist .num small { font-size: 11px; color: var(--muted); }
ul.news.cond { columns: 2 320px; column-gap: 28px; } ul.news.cond li { break-inside: avoid; font-size: 13.5px; }

/* onces y estilo: nombres legibles y duelos en tarjetas */
.pitch .pl { font: 600 13px var(--body) !important; letter-spacing: .01em; fill: #fff !important; paint-order: stroke; stroke: rgba(8,20,32,.6) !important; stroke-width: 2.4px !important; stroke-linejoin: round; }
.lineup { grid-template-columns: minmax(0, 420px) minmax(0, 1fr) !important; gap: 22px !important; align-items: start; }
.dl-grid { display: grid; gap: 10px; }
.dl-card { border: 1px solid var(--line); border-left: 4px solid var(--navy); padding: 10px 12px; display: grid; gap: 8px; }
.dl-h { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 14px; } .dl-h b { font: 700 15px var(--display); text-transform: uppercase; }
.dl-r { margin-left: auto; font: 700 10.5px var(--display); font-style: normal; text-transform: uppercase; letter-spacing: .05em; padding: 3px 8px; }
.dl-r.r-bajo { background: #e3f1e8; color: var(--good); } .dl-r.r-medio { background: #fbf0dc; color: var(--warn); } .dl-r.r-alto { background: #f8e1de; color: var(--bad); }
.dl-b { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
.dl-b small { display: block; font: 700 10.5px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--muted); margin-bottom: 4px; }
.dl-b ul { list-style: none; margin: 0; padding: 0; display: grid; gap: 5px; }
.dl-b li { display: grid; grid-template-columns: minmax(0, 1fr) 70px 28px; gap: 8px; align-items: center; font-size: 13.5px; }
.dl-n { min-width: 0; } .dl-n small { display: block; font: 400 11px var(--body); text-transform: none; letter-spacing: 0; margin: 0; }
.dl-bar { height: 6px; background: #edf1f5; } .dl-bar i { display: block; height: 100%; background: var(--navy); }
.dl-b li b { font: 700 14px var(--display); text-align: right; }
/* selector por pestañas (mercados de jugador) */
.seg { min-width: 0; max-width: 100%; }   /* dentro de un .panel en rejilla, sin esto los botones ensanchan toda la página en el móvil */
.seg-tabs { display: flex; flex-wrap: wrap; border: 1px solid var(--navy); margin-bottom: 10px; width: fit-content; max-width: 100%; }
.seg-tabs button { border: 0; background: var(--surface); color: var(--navy); padding: 7px 12px; font: 700 12.5px var(--display); text-transform: uppercase; letter-spacing: .03em; cursor: pointer; }
.ti-b { margin-top: 18px; }
.ti-b > h3 { font: 700 12px var(--display); letter-spacing: .14em; text-transform: uppercase; color: var(--navy); margin: 0 0 10px; padding-left: 10px; border-left: 3px solid #f0b23e; }
.lj-tabs, .pt-tabs { margin-top: 4px; }
.j5-sel { margin: 0 0 12px; }
.j5-ir { display: inline-block; margin-top: 10px; }
.seg-tabs button + button { border-left: 1px solid var(--line); } .seg-tabs button[aria-pressed="true"] { background: var(--navy); color: #fff; }
.pm-list { list-style: none; margin: 0; padding: 0; display: grid; gap: 0; max-width: 760px; }
.pm-list li { display: grid; grid-template-columns: 22px 20px minmax(0, 1fr) minmax(80px, 220px) 46px 76px; gap: 10px; align-items: center; padding: 7px 0; border-bottom: 1px solid #edf0f3; }
.pm-list .rk { color: var(--muted); font: 700 12px var(--display); }
.pm-n b { display: block; font: 500 14px var(--body); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } .pm-n small { font-size: 11.5px; color: var(--muted); }
/* móvil (20/12/2026): los nombres largos de jugador bajan de línea en vez de cortarse con «…» */
@media (max-width: 560px) {
  html body .pm-n b { white-space: normal; overflow: visible; text-overflow: clip; overflow-wrap: anywhere; line-height: 1.2; }
  html body .lu-cb li span { overflow: visible; white-space: normal; text-overflow: clip; flex-wrap: wrap; row-gap: 0; }
  html body .lu-cb li span a { min-width: 0; overflow-wrap: anywhere; }
}
.pm-bar { height: 8px; background: #edf1f5; } .pm-bar i { display: block; height: 100%; background: var(--navy); }
.pm-p { font: 700 16px var(--display); text-align: right; } .pm-q { font-size: 11.5px; color: var(--muted); text-align: right; }
/* todos los mercados: rangos dibujados y tarjetas por grupo */
.rg-grid, .pr-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(330px, 1fr)); gap: 12px; }
.rg-card, .pr-card { border: 1px solid var(--line); padding: 4px 14px 12px; }
.rg-r { display: grid; grid-template-columns: minmax(0, 150px) 1fr 34px; gap: 10px; align-items: center; padding: 8px 0 14px; border-bottom: 1px solid #f0f3f6; }
.rg-n { font-size: 13.5px; } .rg-v { font: 700 18px var(--display); color: var(--navy); text-align: right; }
.rg-t { position: relative; height: 12px; background: #f1f4f7; }
.rg-t i { position: absolute; top: 0; bottom: 0; } .rg-w { background: #c9d6e3; } .rg-c { background: #6f8fb0; } .rg-m { width: 3px; margin-left: -1px; top: -3px !important; bottom: -3px !important; background: var(--navy); }
.rg-t small { position: absolute; top: 14px; transform: translateX(-50%); font: 700 10.5px var(--display); color: var(--muted); }
.rg-leg i { display: inline-block; width: 12px; height: 8px; margin: 0 4px 0 8px; vertical-align: 0; } .rg-leg .lg-m { width: 3px; background: var(--navy); } .rg-leg .lg-c { background: #6f8fb0; } .rg-leg .lg-w { background: #c9d6e3; }
.pr-r { display: grid; grid-template-columns: minmax(0, 1fr) 70px 40px; gap: 4px 10px; align-items: center; padding: 6px 0; border-bottom: 1px solid #f0f3f6; }
.pr-n { grid-column: 1 / -1; font-size: 11.5px; color: var(--muted); }
.pr-s { font: 500 14px var(--body); } .pr-b { height: 6px; background: #edf1f5; } .pr-b i { display: block; height: 100%; background: var(--navy); }
.pr-r em { font: 700 14px var(--display); font-style: normal; text-align: right; }
/* balance de la jornada */
.np-ms { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 14px; padding: 12px 0; border-top: 1px solid var(--navy); border-bottom: 1px solid var(--line); margin-bottom: 4px; }
.np-m { display: grid; gap: 4px; } .np-m > span { font: 700 11.5px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--muted); }
.np-m b { font: 700 30px/1 var(--display); color: var(--navy); } .np-m b small { font-size: 16px; color: var(--muted); } .np-m > small { font-size: 12px; color: var(--muted); }
.np-cs { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 8px; }
.np-c { display: grid; gap: 5px; padding: 8px 10px; border: 1px solid var(--line); border-top: 3px solid var(--line-2); text-decoration: none; color: var(--fg); }
.np-c:hover { border-color: var(--navy); } .np-c.lv-lo { border-top-color: var(--bad); } .np-c.lv-md { border-top-color: var(--warn); } .np-c.lv-hi { border-top-color: var(--good); }
.np-t { display: flex; align-items: center; gap: 6px; } .np-t b { font: 700 17px var(--display); }
.np-cb { height: 5px; background: #edf1f5; } .np-cb i { display: block; height: 100%; background: var(--navy); }
.np-c.lv-lo .np-cb i { background: var(--bad); } .np-c.lv-md .np-cb i { background: var(--warn); } .np-c.lv-hi .np-cb i { background: var(--good); }
.np-c small { font-size: 12px; color: var(--muted); }
.np-tag { justify-self: start; font-style: normal; font-size: 10.5px; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; background: var(--ambar, #f0b23e); color: var(--navy, #12263a); padding: 1px 6px; }
/* Dinamismo: respuesta al toque, tarjetas que se elevan, transición al cambiar de vista */
button, .pp-btn, .go-tab, .qb, .bx, .appbar a, .fnav button, .jnav button, .seg-tabs button, .legal summary, .vcard, .q-file {
  transition: background-color .15s ease, color .15s ease, border-color .15s ease, transform .12s ease, box-shadow .18s ease; }
button:active:not(:disabled), .pp-btn:active, .go-tab:active, .q-file:active { transform: scale(.96); }
.fx, .mrow, .tile, .rc, .nw, .gs, .tb, .ptpick, .quin, .np-c, .dl-card, .pr-card, .rg-card, .qrow.lk, .q-up1, .lab-top {
  transition: transform .18s ease, box-shadow .18s ease, border-color .15s ease, background-color .15s ease; }
@media (hover: hover) {
  .fx:hover, .mrow:hover, .rc:hover, .nw:hover, .gs:hover, .tb:hover, .np-c:hover, .qrow.lk:hover {
    transform: translateY(-2px); box-shadow: 0 8px 20px rgba(16, 32, 52, .12); }
  .tile:hover, .ptpick:hover, .quin:hover { transform: translateY(-3px); box-shadow: 0 12px 28px rgba(16, 32, 52, .22); }
}
@media (prefers-reduced-motion: no-preference) {
  .view:not([hidden]), .ftab:not([hidden]), .jd:not([hidden]), section.detail:not([hidden]), #arch-detail > * {
    animation: labIn .3s ease-out both; }
  @keyframes labIn { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: none; } }
}
.lab-top { position: fixed; right: 18px; bottom: 18px; z-index: 50; width: 44px; height: 44px; border: 0; border-radius: 50% !important;
  background: var(--navy); color: #fff; font: 700 20px/44px var(--display); cursor: pointer; box-shadow: 0 6px 18px rgba(0,0,0,.25);
  opacity: 0; transform: translateY(12px); pointer-events: none; transition: opacity .2s ease, transform .2s ease; }
.lab-top.on { opacity: 1; transform: none; pointer-events: auto; } .lab-top:hover { background: #1a3550; }
.ap-list { margin: 12px 0; } .ap-list summary { cursor: pointer; font: 700 13px var(--display); text-transform: uppercase; letter-spacing: .04em; color: var(--navy); }
.ap-list table td { font-size: 13px; } .ap-list table td:nth-child(4) { white-space: normal; min-width: 240px; }
.lt-bars { position: relative; display: flex; align-items: flex-end; gap: 6px; height: 170px; padding-top: 18px; margin-bottom: 26px; border-bottom: 1px solid var(--line); }
.lt-b { flex: 1; position: relative; height: 100%; display: flex; flex-direction: column; justify-content: flex-end; align-items: center; }
.lt-b i { display: block; width: 100%; background: var(--navy); opacity: .85; } .lt-b em { position: absolute; top: -16px; font: 700 11px var(--display); font-style: normal; color: var(--muted); }
.lt-b small { position: absolute; bottom: -18px; font-size: 10.5px; color: var(--muted); }
.lt-t { display: grid; grid-template-columns: minmax(0, 1.4fr) 1fr 44px 110px; gap: 8px; align-items: center; padding: 5px 0; font-size: 13.5px; }
.lt-tb { height: 8px; background: #edf1f5; } .lt-tb i { display: block; height: 100%; background: var(--good); } .lt-t b { font: 700 14px var(--display); text-align: right; } .lt-t small { color: var(--muted); text-align: right; }
.lt-ms { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 8px; }
.lt-m { display: grid; grid-template-columns: 1fr 70px 34px; gap: 8px; align-items: center; padding: 8px 10px; border: 1px solid var(--line); text-decoration: none; color: var(--fg); font-size: 13px; }
.lt-mb { height: 6px; background: #edf1f5; } .lt-mb i { display: block; height: 100%; background: var(--navy); } .lt-m b { font: 700 13px var(--display); text-align: right; }
.rc-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 12px; }
.rc-card { border: 1px solid var(--line); background: var(--surface); }
.rc-h { display: flex; justify-content: space-between; padding: 8px 12px; font: 700 14px var(--display); color: var(--navy); text-decoration: none; border-bottom: 1px solid var(--line); }
.rc-r { display: grid; grid-template-columns: 1fr auto; gap: 2px 10px; padding: 10px 12px; border-left: 4px solid var(--home); }
.rc-r.a { border-left-color: var(--away); border-top: 1px dashed var(--line); }
.rc-t { grid-column: 1 / -1; font: 700 11px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--muted); }
.rc-r > .rc-t { display: block; }   /* sin esto hereda la rejilla de 4 columnas del otro .rc-t y «Con más cuota» se parte en tres líneas */
.rc-r > b { font: 700 15px var(--display); display: flex; flex-wrap: wrap; gap: 2px 6px; align-items: baseline; } .rc-r > b i { font-style: normal; color: var(--muted); } .rc-p { font: 700 18px var(--display); color: var(--navy); text-align: right; }
/* «Con más cuota»: cada «+» va dentro de la selección que le sigue; si no cabe en la línea, salta entera */
.rc-r > b > .rc-u { max-width: 100%; } .rc-r > b > .rc-u > i { margin-right: .4em; }
@media (max-width: 420px) { html body .apm .rc-r.a > b:is(b), html body .apm .rc-r.a > b:is(b) > .rc-u > i { font-size: 17px !important; } }
@media (max-width: 500px) { html body .apm .rc-r.a .rc-o { grid-column: 1; grid-row: 3; justify-self: start; margin-top: 8px; } }   /* la cuota debajo: así las selecciones tienen todo el ancho */
html body .apm .rc-r > b > .rc-u > i { color: #f0b23e !important; font: 400 1em/1 "Anton", sans-serif !important; font-style: normal !important; }
.rc-o { grid-column: 1 / -1; font-size: 12.5px; color: var(--muted); } .rc-o b { color: var(--fg); }
/* «Más info»: el porqué de cada apuesta, plegado (12/12/2026) */
.rc-mi { grid-column: 1 / -1; border: 0; padding: 0; margin-top: 4px; }
.rc-mi > summary { list-style: none; display: inline-flex; align-items: center; gap: 6px; padding: 3px 8px 3px 6px; margin-left: -6px; border-radius: 4px;
  font: 700 11.5px var(--display); text-transform: uppercase; letter-spacing: .06em; color: var(--navy); transition: background .15s; }
.rc-mi > summary::-webkit-details-marker { display: none; }
.rc-mi > summary::before { content: ""; width: 6px; height: 6px; border-right: 2px solid var(--ambar); border-bottom: 2px solid var(--ambar); transform: rotate(-45deg); transition: transform .2s; }
.rc-mi[open] > summary::before { transform: rotate(45deg); }
.rc-mi > summary:hover { background: rgba(15,30,60,.06); }
.rc-mi > p { margin: 6px 0 2px; padding: 2px 0 2px 10px; border-left: 3px solid var(--ambar); font: 400 13.5px/1.5 var(--body, inherit); color: var(--fg); text-align: justify; text-transform: none; }
.rc-mi[open] > p { animation: rcmi .25s ease-out backwards; }
.rc-mx { margin: 6px 0 2px; padding: 2px 0 2px 12px; border-left: 3px solid var(--ambar); text-transform: none; }
.rc-mx p, .rc-mx li { font: 400 13.5px/1.5 var(--body, inherit); color: var(--fg); text-align: justify; }
.rc-mx .rc-mt { margin: 0 0 4px; } .rc-mx .rc-mt b { display: block; margin-bottom: 2px; font: 700 10.5px var(--etiqueta, var(--display)); letter-spacing: .1em; text-transform: uppercase; color: var(--muted); }
.rc-mx .rc-mt + .rc-mt { margin-top: 8px; }
.rc-mx ul.rc-dl { list-style: none; margin: 0 0 6px; padding: 0; display: grid; gap: 4px; }
.rc-mx ul.rc-dl li { position: relative; padding-left: 14px; } .rc-mx ul.rc-dl li::before { content: ""; position: absolute; left: 2px; top: .62em; width: 6px; height: 6px; background: var(--ambar); }
.rc-mx .rc-cl { margin: 6px 0 0; font-weight: 600 !important; }
.rc-mi[open] > .rc-mx { animation: rcmi .25s ease-out backwards; }
@keyframes rcmi { from { opacity: 0; transform: translateY(-4px); } }
@media (prefers-reduced-motion: reduce) { .rc-mi[open] > p, .rc-mi[open] > .rc-mx { animation: none; } .rc-mi > summary::before { transition: none; } }
.fx .tm .live { display: block; font: 700 10px var(--display); font-style: normal; text-transform: uppercase; letter-spacing: .04em; color: #8a5a10; }
@media (max-width: 960px) { .fx .tm .live { display: inline; margin-left: 8px; } }
.rc-res { text-align: right; align-self: center; } .rc-done .rc-r > b { align-items: center; } .ax-rec .rc-card { max-width: 640px; }
.ci-list { border: 1px solid var(--line); background: var(--surface); } .ci-m + .ci-m { border-top: 1px solid var(--line); }
.ci-m > summary { display: grid; grid-template-columns: 46px minmax(0, 1fr) auto auto; gap: 4px 12px; align-items: center; padding: 9px 12px; cursor: pointer; list-style: none; }
.ci-m > summary::-webkit-details-marker { display: none; } .ci-d { color: var(--muted); font-size: 12.5px; } .ci-p { font-weight: 600; overflow-wrap: anywhere; }
.ci-k { display: inline-flex; gap: 7px; font-size: 15px; } .ci-n { color: var(--muted); font-size: 12.5px; white-space: nowrap; } .ci-m > .sgp { padding: 0 12px 12px; }
/* «Elige un partido» en formato «Pizarra azul» (elegido el 10/12/2026 entre Marcador, Pizarra azul y Tira) */
.apks { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 10px; margin-bottom: 14px; }
@media (min-width: 900px) { .apks[style] { grid-template-columns: repeat(var(--nc), minmax(0, 1fr)); } }
.apk { position: relative; display: grid; justify-items: center; gap: 6px; padding: 12px 8px 14px; background: #1b3550; border: 0; border-radius: 0;
  box-shadow: inset 0 0 0 1px rgba(255,255,255,.14), 0 12px 24px -18px rgba(18,38,58,.7);
  font: inherit; color: #fff; cursor: pointer; text-align: center; transition: transform .18s, box-shadow .18s, background-color .2s; }
.apk::after { content: ""; position: absolute; left: 0; right: 0; bottom: 0; height: 4px; background: #f0b23e; transform: scaleX(0); transition: transform .25s; }
.apk:hover { transform: translateY(-2px); background: #213f5f; }
.apk[aria-pressed="true"] { background: #24476b; box-shadow: inset 0 0 0 2px rgba(255,255,255,.75), 0 16px 28px -16px rgba(18,38,58,.8); }
.apk[aria-pressed="true"]::after { transform: none; }
.apk:focus-visible { outline: 2px solid #f0b23e; outline-offset: 2px; }
.apk-c { display: flex; align-items: center; gap: 8px; } .apk-c u { width: 10px; height: 3px; background: #f0b23e; transform: skewX(-20deg); }
.apk-c .cr { filter: drop-shadow(0 2px 3px rgba(0,0,0,.45)); }
.apk-n { font: 400 14.5px/1.15 var(--titular, var(--display)); text-transform: uppercase; letter-spacing: .02em; color: #fff; min-width: 0; overflow-wrap: anywhere; }
.apk small { font: 700 11px var(--display); letter-spacing: .08em; text-transform: uppercase; color: #ffd28a; }
.apk-s { display: inline-flex; align-items: center; gap: 3px; font: 400 21px/1 var(--titular, "Anton", sans-serif); letter-spacing: .02em; color: #fff; padding: 5px 8px 4px; background: rgba(0,0,0,.28); box-shadow: inset 0 -3px 0 #f0b23e; white-space: nowrap; }
.apk-s i { font-style: normal; color: #ffd28a; }
.apm-sc { display: inline-block; margin: 0 6px; padding: 1px 8px; background: #f0b23e; color: #12263a; font: 400 .95em/1.2 var(--titular, "Anton", sans-serif); }
@media (max-width: 560px) { html body .apm.apm-jug .rc-r { grid-template-columns: minmax(0, 1fr) !important; row-gap: 8px; } html body .apm.apm-jug .rc-r > * { grid-column: 1 !important; grid-row: auto !important; text-align: left; justify-self: start; } html body .apm.apm-jug .rc-r > b { order: 1; } html body .apm.apm-jug .rc-r > .rc-res { order: 2; } html body .apm.apm-jug .rc-r > .rc-o { order: 3; } }
@media (max-width: 860px) {   /* Apuestas: el selector de jornada va debajo del título y a todo el ancho (21/12/2026) */
  .vst-ap .vst-in { grid-template-columns: minmax(0, 1fr); grid-template-areas: "k" "t" "x" "n"; }
  .vst-ap .vst-x { justify-self: stretch; } .vst-ap .jnav-w { align-items: stretch; }
  .vst-ap .jnav { width: 100%; } .vst-ap .jnav select { flex: 1; min-width: 0; max-width: none !important; height: 44px; font: 700 22px/1 var(--display); text-transform: uppercase; padding: 0 12px; }
}
.apk-r { display: grid; justify-items: center; gap: 4px; min-width: 0; max-width: 100%; }   /* P7 (21/12/2026): la recomendada y su cuota, en pequeño */
.apk-r b { font: 600 12.5px/1.25 var(--display); color: #e8eff7; overflow-wrap: anywhere; }
.apk-r em { font: 700 12.5px/1 var(--display); font-style: normal; background: #f0b23e; color: #12263a; padding: 3px 8px 2px; transform: skewX(-8deg); }
@media (max-width: 560px) { .apks { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; } .apk { padding: 10px 6px 12px; } .apk-c .cr { --s: 28px !important; } }
@media (prefers-reduced-motion: reduce) { .apk, .apk::after { transition: none; } .apk:hover { transform: none; } }
.apm { display: grid; gap: 12px; padding: 16px; background: var(--surface); border: 1px solid var(--line); margin-bottom: 12px; }
.apm-h { display: grid; grid-template-columns: auto minmax(0, 1fr) auto auto; align-items: center; gap: 12px; padding-bottom: 12px; border-bottom: 1px solid var(--line); }
.apm-t b { display: block; font: 700 20px/1.15 var(--display); text-transform: uppercase; color: var(--navy); } .apm-t small { font: 500 12.5px var(--display); text-transform: uppercase; color: var(--muted); }
.apm-go { font: 700 12.5px var(--display); text-transform: uppercase; letter-spacing: .04em; color: var(--accent); text-decoration: none; white-space: nowrap; }
.apm .rc-card { border: 0; }
.apm-s h3 { margin: 4px 0 6px; font: 700 13px var(--display); text-transform: uppercase; letter-spacing: .04em; color: var(--navy); }
.apm-s ul { list-style: none; margin: 0; padding: 0; display: grid; }
.apm-s li { display: grid; grid-template-columns: minmax(0, 1fr) auto auto; gap: 4px 14px; align-items: baseline; padding: 8px 0; border-top: 1px dashed var(--line); font-size: 14px; }
.apm-s li span { font: 700 14px var(--display); color: var(--navy); } .apm-s li em { font-style: normal; font-size: 12.5px; color: var(--muted); }
/* Apuestas: cada partido es un billete (elegido el 10/12/2026) */
.apm { padding: 0; gap: 0; border: 1px solid var(--line); box-shadow: 0 1px 0 rgba(18,38,58,.08), 0 14px 30px -22px rgba(18,38,58,.45); }
.apm-h { background: var(--navy); color: #fff; padding: 14px 18px; border-bottom: 4px solid #f0b23e; }
.apm-h .cr { filter: drop-shadow(0 2px 4px rgba(0,0,0,.35)); }
.apm-t b { font: 400 22px/1.1 var(--titular, var(--display)); letter-spacing: .02em; color: #fff; } .apm-t small { color: #b3c1d0; letter-spacing: .08em; }
.apm-go { color: #f0b23e; padding: 6px 10px; border-radius: 3px; transition: background-color .15s; } .apm-go:hover { background: rgba(255,255,255,.12); }
.apm .rc-card { padding: 0; }
.apm .rc-r { border-left: 0; padding: 14px 18px; grid-template-columns: minmax(0, 1fr) auto; align-items: center; border-top: 0; border-bottom: 1px dashed var(--line); }
.apm .rc-t { display: block; grid-column: 1 / -1; padding: 0; font: 700 11px var(--display); letter-spacing: .12em; }
.apm .rc-r > b { grid-column: 1; font: 400 22px/1.15 var(--titular, var(--display)); text-transform: uppercase; color: var(--navy); letter-spacing: .01em; }
.apm .rc-r.a > b { font: 600 14px/1.4 var(--body); text-transform: none; color: var(--fg); gap: 5px 6px; align-items: center; }
.apm .rc-r.a > b span { background: var(--surface-2, #f1f4f8); padding: 4px 9px; } .apm .rc-r.a > b i { font-weight: 700; }
.apm .rc-p:empty { display: none; }
.apm .rc-o { grid-column: 2; grid-row: 2; display: grid; justify-items: center; align-self: center; background: #f0b23e; color: #12263a; padding: 6px 13px 7px;
  transform: skewX(-8deg); font: 700 9.5px var(--display); text-transform: uppercase; letter-spacing: .1em; }
.apm .rc-o b { font: 400 25px/1 var(--titular, var(--display)); color: #12263a; letter-spacing: 0; }
.apm .rc-r.a .rc-o { background: var(--navy); color: #b3c1d0; } .apm .rc-r.a .rc-o b { color: #fff; }
.apm > .note { padding: 14px 18px; margin: 0; }
.apm-s { padding: 14px 18px 16px; } .apm-s h3 { font: 700 11px var(--display); letter-spacing: .12em; color: var(--muted); margin: 0 0 8px; }
.apm-s ul { display: flex; flex-wrap: wrap; gap: 6px; }
.apm-s li { display: inline-flex; align-items: center; gap: 8px; padding: 4px 4px 4px 10px; border: 1px solid var(--line); font-size: 13px; }
.apm-s li b { font-weight: 600; text-align: left; } .apm-s li span:empty { display: none; }   /* sin justificar: en el móvil abría huecos */
.apm-s li em { font: 700 12.5px var(--display); color: var(--navy); background: var(--surface-2, #f1f4f8); padding: 2px 7px; }
.apm-s li em i { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
.mjp { display: grid; grid-template-columns: 62px minmax(0, 1fr); gap: 14px; align-items: center; margin-top: 14px; padding: 12px 14px; background: var(--surface);
  border-left: 4px solid #f0b23e; box-shadow: 0 1px 0 rgba(18,38,58,.06), 0 10px 22px -18px rgba(18,38,58,.5); max-width: 520px; }
.mjp-an { width: 62px; height: 62px; border-radius: 50% !important; background: conic-gradient(#f0b23e 0 var(--p), #e3e8ee 0); display: grid; place-items: center; }
.mjp-an span { width: 48px; height: 48px; border-radius: 50% !important; background: #fff; display: grid; place-items: center; font: 400 21px/1 var(--titular, "Anton"), sans-serif; color: #12263a; }
.mjp-tx { display: grid; gap: 2px; min-width: 0; } .mjp-tx small { font: 700 11px var(--display); letter-spacing: .1em; text-transform: uppercase; color: var(--muted); }
.mjp-tx b { font: 700 17px/1.2 var(--body); color: #12263a; } .mjp-tx b a.pl { color: inherit; }
.mjp-tx em { display: inline-flex; align-items: center; gap: 6px; font: 500 12.5px var(--display); font-style: normal; color: var(--muted); }
.mjp-cf { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 6px; } .mjp-cf span { background: #eef2f6; padding: 3px 7px; font: 600 12.5px var(--body); color: #12263a; }
@media (prefers-reduced-motion: no-preference) { .mjp-an { animation: mjp-an 1s cubic-bezier(.2,.7,.2,1) backwards; } }
@property --p { syntax: '<percentage>'; inherits: true; initial-value: 0%; }
@keyframes mjp-an { from { --p: 0%; } }
h3.apm-ft { margin: 0 0 8px; font: 700 13px var(--display); text-transform: uppercase; letter-spacing: .04em; color: var(--navy); }
.apm-f { margin-bottom: 0; }
@keyframes apm-in { from { opacity: 0; transform: translateY(16px); } to { opacity: 1; transform: none; } }
.apm.entra { animation: apm-in .55s cubic-bezier(.2, .7, .2, 1) backwards; }
.apm.entra .rc-r, .apm.entra .apm-s { animation: apm-in .6s cubic-bezier(.2, .7, .2, 1) backwards; }
.apm.entra .rc-r + .rc-r { animation-delay: .08s; } .apm.entra .apm-s { animation-delay: .16s; }
@media (prefers-reduced-motion: reduce) { .apm.entra, .apm.entra .rc-r, .apm.entra .apm-s { animation: none; } }
@media (max-width: 560px) { .apks { grid-template-columns: 1fr 1fr; } .apm-h { grid-template-columns: auto minmax(0, 1fr) auto; } .apm-go { grid-column: 1 / -1; }
  .apm-t b { font-size: 17px; } .apm .rc-r { padding: 12px 14px; } .apm .rc-r > b { font-size: 19px; } .apm-s { padding: 12px 14px; } }
.ap-more { margin-top: 18px; } .ap-more > summary { cursor: pointer; font: 700 13px var(--display); text-transform: uppercase; letter-spacing: .04em; color: var(--navy); }
.ap-more > section { margin-top: 16px; } .ap-more > section:last-child { margin-bottom: 8px; }   /* 13/12/2026: títulos pegados al desplegar */
/* Pie común y aviso legal */
.sitef { display: grid; gap: 6px; margin-top: 28px; padding-top: 18px; border-top: 1px solid var(--line); font-size: 12.5px; color: var(--muted); }
.sitef p { margin: 0; }
.legal { margin-top: 6px; } .legal summary { cursor: pointer; list-style: none; display: inline-flex; gap: 6px; align-items: center; font: 700 13px var(--display); text-transform: uppercase; letter-spacing: .04em; color: var(--navy); }
.lg-b { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 14px 22px; margin-top: 12px; padding: 14px 16px; background: var(--surface); border: 1px solid var(--line); }
.lg-b h4 { margin: 0 0 4px; font: 700 13px var(--display); text-transform: uppercase; letter-spacing: .03em; color: var(--fg); }
.lg-b p { margin: 0; font-size: 13px !important; line-height: 1.5 !important; color: var(--muted) !important; } .lg-b a { color: var(--navy); }
.lg-b > div { grid-column: span 2; } .lg-b > div:nth-child(n+4) { grid-column: span 3; } .lg-b .lg-d { grid-column: 1 / -1; font-size: 12px !important; }
.legal summary::-webkit-details-marker { display: none; } .legal summary::before { content: "+"; font-size: 15px; width: 14px; }
.legal[open] summary::before { content: "–"; }
.lg-b .lg-anx { grid-column: 1 / -1 !important; border-top: 1px solid var(--line); padding-top: 10px; } .lg-b .lg-anx p { margin: 0 0 6px; font-size: 12px !important; }
@media (max-width: 760px) { .lg-b { grid-template-columns: 1fr; } .lg-b > div, .lg-b > div:nth-child(n+4) { grid-column: auto; } }
/* Lectura del partido */
.lx-hd { display: grid; grid-template-columns: 1fr auto 1fr; gap: 10px; align-items: center; margin-bottom: 8px; }
.lx-hd b { font: 700 16px var(--display); color: var(--navy); } .lx-hd b:last-child { text-align: right; }
.lx-hd span { font-size: 12px; color: var(--muted); text-align: center; }
.lx-m { padding: 10px 0; border-top: 1px solid var(--line); } .lx-m h4 { margin: 0 0 8px; font: 700 12.5px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--muted); text-align: center; }
.lx-r { display: grid; grid-template-columns: 74px minmax(0, 1fr) minmax(120px, 190px) minmax(0, 1fr) 74px; gap: 8px; align-items: center; padding: 3px 0; }
.lx-v { font: 700 15px var(--display); color: var(--navy); line-height: 1.05; } .lx-v.a { text-align: right; }
.lx-v small { display: block; font: 400 11px var(--body); color: var(--muted); }
.lx-n { font-size: 12.5px; text-align: center; color: var(--fg); line-height: 1.25; }
.lx-b { height: 8px; background: #edf1f5; display: flex; } .lx-b.h { justify-content: flex-end; }
.lx-base { margin: 0 0 10px; font: 600 11.5px var(--display, "Roboto Condensed", sans-serif); text-transform: uppercase; letter-spacing: .1em; color: var(--muted); text-align: left !important; }
.lx-ley { display: flex; flex-wrap: wrap; justify-content: center; align-items: center; gap: 4px 6px; margin: 6px 0 4px; font: 500 12px var(--body); color: var(--muted); text-align: center !important; }
.lx-ley i { display: inline-block; width: 16px; height: 8px; border-radius: 2px; } .lx-k { display: inline-flex; align-items: center; gap: 6px; white-space: nowrap; margin: 0 6px; }   /* cada cuadrito con su palabra (17/12/2026) */
.lx-ley i.good { background: var(--good); } .lx-ley i.bad { background: var(--bad); } .lx-ley i.mid { background: var(--navy); opacity: .55; }
.lx-b i { display: block; height: 100%; } .lx-b i.good { background: var(--good); } .lx-b i.bad { background: var(--bad); } .lx-b i.mid { background: var(--navy); opacity: .55; }
.lx-st { display: grid; gap: 2px; padding: 6px 0; font-size: 13px; } .lx-st em { font-style: normal; font-weight: 700; }
.lx-cx { margin: 0; padding: 0; list-style: none; display: grid; gap: 10px; } .lx-cx li { font-size: 14px; line-height: 1.5; padding: 10px 12px; background: var(--surface); border-left: 3px solid var(--accent); }
.lx-tag { display: inline-block; margin-right: 8px; padding: 2px 6px; font: 700 11px var(--display); text-transform: uppercase; letter-spacing: .04em; background: var(--navy); color: #fff; }
.lx-a { font-size: 14px; margin: 0 0 10px; }
.lx-e { display: grid; grid-template-columns: 120px 1fr; gap: 2px 12px; align-items: center; padding: 6px 0; border-top: 1px solid var(--line); }
.lx-e b { font: 700 14px var(--display); } .lx-e small { grid-column: 2; font-size: 12.5px; color: var(--muted); }
.lx-ep { grid-row: span 2; height: 8px; background: #edf1f5; } .lx-ep i { display: block; height: 100%; background: var(--navy); }
/* Pestaña Análisis: capítulos a todo el ancho, de arriba abajo */
.crl { cursor: pointer; transition: transform .12s; } .crl:hover { transform: scale(1.12); }
.lchart .el { font: 600 12px var(--body, inherit); fill: var(--fg); } .lchart .el .ev { font-weight: 400; fill: var(--muted); }
.lchart .hv { fill: transparent; cursor: crosshair; } .lchart .hv:hover { fill: rgba(18, 38, 58, .06); }
.lt-b { position: relative; } .lt-b u { position: absolute; left: 2px; right: 2px; height: 2px; background: var(--fg); text-decoration: none; }
.lt-tb { position: relative; } .lt-tb u { position: absolute; top: -3px; bottom: -3px; width: 2px; background: var(--fg); text-decoration: none; }
.axc-h { align-items: center; } .axc-h h3 { flex: 1; }
.axc .panel { border: 0; padding: 0; background: transparent; box-shadow: none; } .axc .panel > h3:first-child { display: none; }
.axc .surp { border: 0; padding: 0; margin: 0; background: transparent; } .axc .surp > h3 { display: none; }
.ax-surp { border-left: 4px solid var(--bad); }
.cf .verdict { margin: 0 0 8px; } .cf-t { font-size: 15.5px; line-height: 1.6; color: var(--fg); margin: 0 0 10px; }
.ar-gl { display: grid; grid-template-columns: 1fr auto 1fr; gap: 12px; align-items: start; margin: 2px 0 12px; }
.ar-gl ul { list-style: none; margin: 0; padding: 0; font-weight: 600; } .ar-gl ul.h { text-align: right; }
.ar-gl li { padding: 2px 0; } .ar-gl > span { font-size: 18px; line-height: 1.4; opacity: .7; }
.ar-xi { margin: 4px 0 8px; line-height: 1.55; } .hsc.fut { font-size: 26px; opacity: .8; } .fut-n { margin: 18px 4px; color: var(--muted, #667); font-weight: 600; } .ar-mas { margin: 14px 2px; font-weight: 700; }
.ax-lu .lu-card { max-width: 760px; margin: 0 auto; width: 100%; }
.ax { display: grid; gap: 14px; counter-reset: axc; }
.axc { background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 18px 20px; display: grid; grid-template-columns: minmax(0, 1fr); gap: 14px; min-width: 0; }
.axc-h { display: flex; gap: 14px; align-items: flex-start; padding-bottom: 12px; border-bottom: 1px solid var(--line); }
.axc-n { flex: 0 0 34px; height: 34px; display: grid; place-items: center; border-radius: 50%; background: var(--navy); color: #fff; font: 700 16px var(--display); }
.axc-h h3 { min-width: 0; overflow-wrap: anywhere; margin: 0; font: 700 18px var(--display); color: var(--fg); text-transform: none; letter-spacing: 0; }
.axc-h p { margin: 2px 0 0; color: var(--muted); font-size: 13.5px; }
.ax-hero { background: linear-gradient(180deg, var(--surface-2), var(--surface)); border-top: 4px solid var(--navy); }
.ax-hero .axc-n { background: var(--accent); }
.ax-plan { max-width: none; } .ax-hero .ax-plan .an-h { display: none; }
.ax-bul { margin: 0; padding: 0; list-style: none; display: grid; gap: 6px; }
.ax-bul li { position: relative; padding-left: 18px; font-size: 15px; line-height: 1.55; color: var(--fg); }
.ax-bul li::before { content: ""; position: absolute; left: 2px; top: .62em; width: 7px; height: 7px; border-radius: 2px; background: var(--accent); } .ax-plan .an-p { font-size: 15.5px; line-height: 1.6; color: var(--fg); margin: 0 0 6px; }
.kp-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(170px, 100%), 1fr)); gap: 10px; }
@media (min-width: 761px) { .kp-row:has(> :nth-child(5):last-child) { grid-template-columns: repeat(6, minmax(0, 1fr)); }
  .kp-row:has(> :nth-child(5):last-child) > * { grid-column: span 2; } .kp-row:has(> :nth-child(5):last-child) > :nth-child(n+4) { grid-column: span 3; } }
@media (max-width: 760px) { .kp-row > :nth-child(odd):last-child { grid-column: 1 / -1; } }
.kp { min-width: 0; overflow-wrap: anywhere; border: 1px solid var(--line); border-radius: 8px; padding: 10px 12px; background: var(--surface); display: grid; gap: 4px; align-content: start; }
.kp-l { font: 700 11px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--muted); }
.kp-v { display: flex; justify-content: space-between; font: 700 20px var(--display); } .kp-v b { color: var(--fg); }
.kp-v.kp-1 { justify-content: center; font-size: 17px; text-align: center; }
.kp-b { display: flex; height: 8px; gap: 2px; } .kp-b i { display: block; height: 100%; } .kp-b .h { background: var(--ch, var(--home)); } .kp-b .a { background: var(--ca, var(--away)); }
.kp-t { display: flex; justify-content: space-between; gap: 6px; font-size: 11.5px; color: var(--muted); } .kp-t span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.kp small { font-size: 11.5px; color: var(--muted); }
.axc .lx { padding: 0; border: 0; }
.axc-st { display: grid; grid-template-columns: 1fr 1fr; gap: 10px 20px; } .axc-st h4 { grid-column: 1 / -1; margin: 4px 0 0; }
.ax-xi { display: grid; grid-template-columns: minmax(0, 5fr) minmax(0, 7fr); gap: 20px; align-items: start; }
.ax-xi.solo { grid-template-columns: 1fr; }
.ax-pitch { position: sticky; top: 64px; } .ax-pitch h4, .ax-duel > h4 { margin-top: 0; }
.ax-bajas { margin-bottom: 12px; padding: 10px 12px; background: var(--surface-2); border-left: 3px solid var(--bad); } .ax-bajas .an-ul { margin: 0; }
.cx-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 12px; }
.cx-c { display: grid; gap: 8px; align-content: start; padding: 12px 14px; border: 1px solid var(--line); border-left: 4px solid var(--accent); border-radius: 6px; }
.cx-c .lx-tag { justify-self: start; } .cx-c p { margin: 0; font-size: 14px; line-height: 1.5; color: var(--fg); }
.cx-f { height: 4px; background: var(--surface-2); } .cx-f i { display: block; height: 100%; background: var(--accent); }
.cx-c small { font-size: 12.5px; color: var(--muted); } .cx-c small b { color: var(--fg); }
.es-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 12px; }
.es-c { display: grid; gap: 6px; align-content: start; padding: 12px 14px; border: 1px solid var(--line); border-radius: 6px; }
.es-p { font: 700 28px var(--display); color: var(--navy); line-height: 1; } .es-c h4 { margin: 0; font: 700 14px var(--display); }
.es-c p { margin: 0; font-size: 13px; line-height: 1.5; color: var(--muted); } .es-c .lx-cb, .es-c .lx-cbw { grid-column: auto; margin: 0; }
.ts-grid { display: grid; gap: 0; border-top: 1px solid var(--line); }
.ts-c { display: grid; grid-template-columns: 54px minmax(80px, 180px) 1fr; gap: 14px; align-items: center; padding: 9px 4px; border-bottom: 1px solid var(--line); }
.ts-p { font: 700 18px var(--display); color: var(--navy); } .ts-b { height: 8px; background: var(--surface-2); } .ts-b i { display: block; height: 100%; background: var(--navy); }
.ts-c p { margin: 0; font-size: 14px; color: var(--fg); }
.ts-c.acierto p b { color: var(--good); } .ts-c.fallo p b { color: var(--bad); }
.ax-claves, .ax-fallar { max-width: 90ch; } .ax-claves .an-h, .ax-fallar .an-h { margin-top: 4px; }
.ax-fallar { padding: 10px 14px; background: #fff7e6; border-left: 3px solid var(--warn); } .ax-fallar .an-p { color: var(--fg); margin: 0; }
.axc .ctx { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 10px; }
.axc .ctx li { padding: 10px 12px; background: var(--surface-2); border-radius: 6px; font-size: 13.5px; }
.axc .ctx li b { display: block; font: 700 11px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--muted); margin-bottom: 2px; }
.cmp-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0 40px; align-items: start; }
.cmp-grid > .cmp-hd { grid-column: 1 / -1; }
@media (max-width: 720px) { .cmp-grid { grid-template-columns: minmax(0, 1fr); } }
@media (max-width: 760px) { .axc { padding: 14px; } .ax-xi, .axc-st { grid-template-columns: 1fr; } .kp-row { grid-template-columns: 1fr 1fr; }
  .ts-c { grid-template-columns: 46px 1fr; } .ts-b { display: none; } .ax-pitch { position: static; } .axc-h h3 { font-size: 16px; } }
.ax-top { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 16px; align-items: start; }
@media (max-width: 900px) { .ax-top { grid-template-columns: 1fr; } }
.lx-prev { margin: 12px 0; } .lx-prev > summary { cursor: pointer; display: flex; align-items: center; gap: 12px; list-style: none; margin: 0; }
.lx-prev > summary::-webkit-details-marker { display: none; } .lx-prev > summary h3 { margin: 0; flex: 1; }
.lx-prev .lx-ver { font: 700 12px var(--body); text-transform: uppercase; letter-spacing: .06em; color: var(--navy); background: #fff4d9; box-shadow: inset 0 -2px 0 var(--ambar, #f0b23e); padding: 6px 12px; border-radius: 999px; transition: background .2s; }
.lx-prev > summary:hover .lx-ver { background: #ffe9b0; } .lx-prev[open] .lx-ver { font-size: 0; } .lx-prev[open] .lx-ver::after { content: 'Plegar'; font-size: 12px; }
.lx-prev[open] > summary { margin-bottom: 12px; }
.lx-cbw { grid-column: 2; display: grid; gap: 3px; margin-top: 4px; } .lx-cbw .lx-cb { grid-column: auto; margin: 0; }
.lx-cbt { font: 600 12px/1.3 var(--body); color: var(--muted); text-align: left !important; }
.lx-cb { grid-column: 2; display: flex; height: 18px; margin-top: 4px; font: 700 11px/18px var(--display); color: #fff; }
.lx-cb i { display: block; text-align: center; overflow: hidden; } .lx-cb .w { background: var(--good); } .lx-cb .d { background: #8a96a3; } .lx-cb .l { background: var(--bad); }
.lx-vg { margin-top: 12px; display: flex; flex-wrap: wrap; gap: 6px; align-items: center; } .lx-vg b { font: 700 12.5px var(--display); text-transform: uppercase; margin-right: 4px; }
.lx-chip { padding: 4px 9px; background: #fff4d6; color: #6b4a00; font-size: 12.5px; }
.lx-ev ul { margin: 0; padding: 0; list-style: none; display: grid; gap: 6px; } .lx-ev li { display: flex; gap: 8px; font-size: 14px; }
.lx-ev li span { font-weight: 700; } .lx-ev li.ok span { color: var(--good); } .lx-ev li.ko span { color: var(--bad); }
@media (max-width: 760px) { .lx-r { grid-template-columns: 56px 1fr 96px 1fr 56px; gap: 6px; } .lx-n { font-size: 11.5px; } .lx-e { grid-template-columns: 80px 1fr; } }
/* Resumen en vídeo (canal oficial de LaLiga) */
/* el resumen en vídeo, formato «Pantalla» (elegido el 10/12/2026): como la imagen de un vídeo, con el play ámbar */
.vcard { position: relative; display: block; aspect-ratio: 16 / 9; max-width: 480px; overflow: hidden; isolation: isolate; color: #fff !important; text-decoration: none;
  background: var(--navy); border-bottom: 4px solid var(--ambar, #f0b23e); box-shadow: 0 12px 26px -16px rgba(18,38,58,.7); }
.vc-ph { position: absolute; inset: 0; z-index: -1; overflow: hidden; background: var(--navy); }
.vc-ph:not(.ft)::before { content: ""; position: absolute; inset: 0; background: radial-gradient(90% 120% at 100% 0%, var(--cc, #1b3550), transparent 70%); opacity: .45; }
.vc-ph.ft::before { content: ""; position: absolute; inset: 0; background-image: var(--ft); background-repeat: no-repeat; background-size: var(--bs, cover);
  background-position: var(--bp, center); transition: transform .5s cubic-bezier(.2,.7,.2,1); }
.vc-ph::after { content: ""; position: absolute; inset: 0; background: linear-gradient(180deg, rgba(18,38,58,.6) 0%, rgba(18,38,58,.18) 40%, rgba(18,38,58,.94) 100%); }
.vc-mk { position: absolute; top: 12px; left: 14px; right: 14px; display: flex; align-items: center; gap: 10px; }
.vc-mk .cr { flex: none; filter: drop-shadow(0 3px 8px rgba(0,0,0,.6)); }
.vc-mk b { font: 400 34px/1 var(--titular); display: flex; align-items: center; gap: 8px; text-shadow: 0 2px 10px rgba(0,0,0,.6); }
.vc-mk b i { display: block; width: 12px; height: 4px; background: var(--ambar, #f0b23e); transform: skewX(-20deg); }
.vc-mk em { font: 400 18px/1.05 var(--titular); font-style: normal; text-transform: uppercase; text-shadow: 0 2px 8px rgba(0,0,0,.6); min-width: 0; overflow-wrap: anywhere; }
.vc-pl { position: absolute; left: 50%; top: 47%; width: 74px; height: 58px; display: grid; place-items: center; background: var(--ambar, #f0b23e);
  transform: translate(-50%, -50%) skewX(-8deg); box-shadow: 0 10px 24px -8px rgba(0,0,0,.7); transition: transform .25s cubic-bezier(.3,1.5,.5,1); }
.vc-pl svg { width: 26px; height: 26px; fill: var(--navy); transform: skewX(8deg); margin-left: 4px; }
.vc-tt { position: absolute; left: 16px; right: 104px; bottom: 12px; display: grid; gap: 3px; }
.vc-tt small { font: 700 11px var(--display); letter-spacing: .12em; text-transform: uppercase; color: var(--ambar, #f0b23e); }
.vc-tt b { font: 400 28px/1 var(--titular); text-transform: uppercase; letter-spacing: .01em; color: #fff; }
.vc-yt { position: absolute; right: 14px; bottom: 14px; display: inline-flex; align-items: center; gap: 6px; font: 700 12px var(--display); letter-spacing: .08em; text-transform: uppercase; color: #dbe5ee; }
.vc-sal { width: 14px; height: 14px; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; flex: none; }
.vcard:hover .vc-ph.ft::before, .vcard:focus-visible .vc-ph.ft::before { transform: scale(1.05); }
.vcard:hover .vc-pl, .vcard:focus-visible .vc-pl { transform: translate(-50%, -50%) skewX(-8deg) scale(1.12); }
.vc-dos { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 420px); gap: 22px; align-items: start; }
.vc-solo .vcard { max-width: none; }
.cr-pend { margin: 0 0 14px; font: 600 15px/1.4 var(--body); color: var(--navy); border-left: 3px solid #f0b23e; padding: 6px 0 6px 12px; text-align: left !important; }
.vc-dos .vcard { max-width: none; margin-top: 4px; } .vc-txt { min-width: 0; }
.vcard.vc-ar { margin: 12px 0 4px; max-width: 440px; }
@media (max-width: 760px) { .vc-dos { grid-template-columns: minmax(0, 1fr); gap: 14px; } .vcard { max-width: none; }
  .vc-mk b { font-size: 28px; } .vc-tt b { font-size: 22px; } .vc-pl { width: 62px; height: 48px; } }
/* en el móvil estrecho: sin el nombre del canal ni la palabra YouTube (queda el icono), escudos y play más pequeños,
   y el play un poco más abajo, entre el marcador y el título (en 320 px el subtítulo pisaba el play) */
@media (max-width: 480px) { .vc-cn, .vc-ytn { display: none; } .vc-tt { right: 40px; bottom: 10px; } .vc-tt small { font-size: 10.5px; }
  .vc-tt b { font-size: 21px; } .vc-mk { top: 10px; gap: 8px; } .vc-mk .cr { --s: 34px !important; } .vc-mk b { font-size: 26px; }
  .vc-mk em { font-size: 15px; } .vc-pl { top: 50%; width: 52px; height: 40px; } .vc-pl svg { width: 20px; height: 20px; } .vc-yt { bottom: 12px; } }
@media (prefers-reduced-motion: reduce) { .vc-ph.ft::before, .vc-pl { transition: none; } }
@media (max-width: 760px) { .lineup { grid-template-columns: 1fr !important; } .dl-b { grid-template-columns: 1fr; }
  .pm-list li { grid-template-columns: 18px 18px minmax(0, 1fr) 42px 64px; } .pm-bar { display: none; } .rg-r { grid-template-columns: minmax(0, 110px) 1fr 30px; } }
"""


# Cabecera de cada pestaña: la misma franja oscura con el campo dibujado que la portada, a todo lo ancho.
VCSS = """
body { overflow-x: clip; }
.vst { position: relative; overflow: hidden; color: #fff; margin: -22px calc(50% - 50vw) 0; padding-inline: calc(50vw - 50%);
  background: radial-gradient(ellipse 50% 120% at 6% -40%, rgba(140,196,245,.26), transparent 70%), linear-gradient(180deg, #0b1825 0%, #10273b 100%); }
.vst::after { content: ""; position: absolute; left: 0; right: 0; bottom: 0; height: 3px; background: linear-gradient(90deg, var(--sky), rgba(140,196,245,.15) 60%, transparent); }
.vst-pitch { position: absolute; right: -60px; top: -150px; width: 560px; max-width: none; height: auto; transform: rotate(-6deg); color: rgba(255,255,255,.05); pointer-events: none; }
.vst-in { position: relative; z-index: 1; display: grid; grid-template-columns: auto minmax(0, 1fr); grid-template-areas: "k x" "t n";
  column-gap: 32px; row-gap: 4px; align-items: center; padding-block: 20px 22px; }
.vst-k { grid-area: k; justify-self: start; display: inline-flex; align-items: center; gap: 8px; font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .14em; color: var(--sky); }
.vst-dot { flex: none; width: 7px; height: 7px; border-radius: 50% !important; background: #3ddc84; position: relative; }
/* el pulso, con transform y opacity (22/12/2026: con box-shadow se repintaba la página en cada cuadro) */
.vst-dot::after { content: ""; position: absolute; inset: 0; border-radius: 50%; background: rgba(61,220,132,.6); opacity: 0; pointer-events: none; animation: vpulso 2.2s 5; }
@keyframes vpulso { 0% { transform: scale(1); opacity: 1; } 70%, 100% { transform: scale(3); opacity: 0; } }
.vst-x { grid-area: x; justify-self: end; }
.vst-t { grid-area: t; margin: 0; font: 700 clamp(30px, 4vw, 42px)/1 var(--display); text-transform: uppercase; letter-spacing: -.01em; color: #fff; white-space: nowrap; }
.vst-t b { color: transparent; background: linear-gradient(90deg, #8cc4f5, #d6ecff 60%, #8cc4f5); -webkit-background-clip: text; background-clip: text; }
.vst-n { grid-area: n; justify-self: end; align-self: end; display: flex; flex-wrap: wrap; justify-content: flex-end; }
.vst-n div { display: flex; align-items: baseline; gap: 9px; padding: 2px 18px; border-left: 1px solid rgba(140,196,245,.25); }
.vst-n div:first-child { border-left: 0; padding-left: 0; } .vst-n div:last-child { padding-right: 0; }
.vst-n b { font: 700 26px/1 var(--display); letter-spacing: -.01em; white-space: nowrap; } .vst-n b small { font-size: .55em; color: var(--sky); margin-left: 3px; letter-spacing: .02em; }
.vst-n span { font-size: 12px; line-height: 1.25; color: #b9c9d8; max-width: 24ch; }
.vst-n a.vst-a { color: #fff; font-weight: 700; border-radius: 3px; text-decoration: underline; text-decoration-color: var(--ambar, #f0b23e); text-decoration-thickness: 2px; text-underline-offset: 3px; }
.vst-n a.vst-a:hover { background: rgba(255,255,255,.12); }
.vst-w .vst-in { grid-template-areas: "k x" "t t" "n n"; } .vst-w .vst-n { justify-self: start; justify-content: flex-start; margin-top: 12px; row-gap: 10px; }
.vst .jnav button, .vst .jnav select { height: 30px; background: rgba(255,255,255,.08); border-color: rgba(255,255,255,.22); color: #fff; }
.vst .jnav button:hover:not(:disabled) { background: rgba(255,255,255,.16); } .vst .jnav select option { color: #14202b; background: #fff; }
.jnav-w { display: flex; align-items: center; justify-content: flex-end; flex-wrap: wrap; gap: 8px 10px; }
.jnow { height: 30px; padding: 0 12px; border: 0; border-radius: 0; background: #f0b23e; color: #12263a; font: 700 12px var(--display); letter-spacing: .06em;
  text-transform: uppercase; cursor: pointer; white-space: nowrap; transition: background-color .15s, transform .15s; }
.jnow:hover { background: #ffc85c; transform: translateY(-1px); } .jnow:focus-visible { outline: 2px solid #fff; outline-offset: 2px; }
.jnow:not([hidden]) { animation: jnow-in .3s cubic-bezier(.2,.8,.2,1) backwards; }
@keyframes jnow-in { from { opacity: 0; transform: translateX(8px); } }
@media (max-width: 860px) { .jnav-w { flex-direction: column; align-items: flex-end; } .jnow { height: 28px; padding: 0 10px; font-size: 11px; } }
@media (prefers-reduced-motion: reduce) { .jnow, .jnow:not([hidden]) { transition: none; animation: none; } }
.vst-q { background: radial-gradient(ellipse 50% 120% at 6% -40%, rgba(255,120,130,.30), transparent 70%), linear-gradient(180deg, #5a0912 0%, #8c1020 100%); }
.vst-q::after { background: linear-gradient(90deg, #ffd0d5, rgba(255,208,213,.2) 60%, transparent); } .vst-q .vst-k { color: #ffd0d5; } .vst-q .vst-t b { background-image: linear-gradient(90deg, #ffc2c9, #fff 60%, #ffc2c9); }
/* títulos de sección con la barra inclinada de la portada */
.sub-h h2, .view > section > .sec-head h2 { display: flex; align-items: center; gap: 10px; }
.sub-h h2::before, .view > section > .sec-head h2::before { content: ""; flex: none; width: 7px; height: 18px; background: var(--accent); transform: skewX(-16deg); }
@media (max-width: 860px) {
  .vst-in, .vst-w .vst-in { grid-template-columns: minmax(0, 1fr) auto; grid-template-areas: "k k" "t x" "n n"; padding-block: 14px 16px; }
  .vst-x { align-self: center; } .vst-t { font-size: 32px; }
  .vst-n, .vst-w .vst-n { justify-self: stretch; justify-content: flex-start; margin-top: 12px; display: grid; grid-template-columns: 1fr 1fr; gap: 10px 14px; }
  .vst-n div, .vst-n div:first-child, .vst-n div:last-child { padding: 0 0 0 10px; border-left: 2px solid rgba(140,196,245,.35); }
  .vst-n b { font-size: 22px; } .vst-n span { font-size: 11.5px; max-width: none; } .vst-pitch { width: 420px; right: -160px; } }
@media (min-width: 861px) {   /* seis cifras (Estadísticas): tres columnas, con los separadores alineados en las dos filas */
  .vst.vst-w .vst-n:has(> div:nth-child(6)) { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); width: 100%; row-gap: 12px; }
  .vst.vst-w .vst-n:has(> div:nth-child(6)) > div { padding: 2px 18px; border-left: 1px solid rgba(140,196,245,.25); }
  .vst.vst-w .vst-n:has(> div:nth-child(6)) > div:nth-child(3n+1) { border-left: 0; padding-left: 0; } }
@media (max-width: 760px) { .vst.vst-w .vst-n:has(> div:nth-child(4)) { row-gap: 14px !important; }
  .vst.vst-w .vst-n:has(> div:nth-child(6)) > div:nth-child(4) { border-left: 0 !important; padding-left: 0 !important; } }
/* B7 (20/12/2026): en el móvil «Jornada 17» salía dos veces (título y selector): el título queda solo para lectores de pantalla y el selector hace de título */
@media (max-width: 860px) {
  .vst-jor .vst-in { grid-template-columns: minmax(0, 1fr); grid-template-areas: "k" "x" "n"; }
  .vst-jor .vst-t { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
  .vst-jor .vst-x { justify-self: stretch; } .vst-jor .jnav-w { align-items: flex-start; }
  .vst-jor .jnav { width: 100%; } .vst-jor .jnav select { flex: 1; min-width: 0; max-width: none !important; height: 44px; font: 700 26px/1 var(--display); text-transform: uppercase; letter-spacing: -.01em; padding: 0 12px; }
}
@media (max-width: 420px) { .vst-t { font-size: 28px; } .vst .jnav select { max-width: 116px; } .vst-in, .vst-w .vst-in { column-gap: 12px; } }   /* con los botones de 44 px la fila no cabía en 390 */
@media (prefers-reduced-motion: reduce) { .vst-dot::after { animation: none; } }
"""
CSS += VCSS
CSS += """
.combo-head .big:empty, .rc-p:empty, .pb-pick em:empty, .ab-ch em:empty, .sc-g span:empty { display: none; }
.fh-t .fh-co, .fh-t .fh-co b { text-transform: none; letter-spacing: 0; } .fh-t .fh-co { display: block; font-size: 13px; color: #c9d6e2; margin: 2px 0 3px; }
/* el entrenador en una línea, nítido y en blanco; el sombreado cubre todo el nombre (9/12/2026) */
.fh-t .fh-co b { display: inline; font: 600 13.5px/1.3 var(--body, Roboto, sans-serif); color: #fff; }
.fh-t .fh-co a.en-a { display: inline-block; padding: 1px 6px; margin: 0 -6px; border-bottom: 0; color: #fff; }
.h2x-b { display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; gap: 12px; max-width: 620px; }
.h2x-s { display: flex; align-items: center; gap: 8px; } .h2x-s.x { flex-direction: column; gap: 0; } .h2x-s.a { justify-content: flex-end; }
.h2x-s b { font: 700 30px/1 var(--display); color: var(--navy); } .h2x-s span { font: 600 11.5px var(--display); text-transform: uppercase; letter-spacing: .04em; color: var(--muted); }
.h2x-bar { display: flex; height: 8px; max-width: 620px; margin: 10px 0 4px; background: var(--line); } .h2x-bar i { display: block; }
.h2x-bar .h { background: var(--navy); } .h2x-bar .x { background: #9aa6b2; } .h2x-bar .a { background: #c58a00; }
.h2x-n { margin: 0 0 12px; font-size: 12.5px; color: var(--muted); }
.h2x-l { list-style: none; margin: 0; padding: 0; max-width: 620px; display: grid; }
.h2x-l li { display: grid; grid-template-columns: 70px minmax(0, 1fr) 64px minmax(0, 1fr); gap: 10px; align-items: center; padding: 7px 0; border-top: 1px solid #edf0f3; }
.h2x-d { font-size: 12px; color: var(--muted); }
.h2x-t { display: flex; align-items: center; gap: 7px; min-width: 0; font-size: 14px; color: var(--muted); white-space: nowrap; overflow: hidden; }
.h2x-t.h { justify-content: flex-end; text-align: right; } .h2x-t.w { color: var(--fg); font-weight: 700; }
.h2x-sc { text-align: center; font: 700 16px var(--display); color: var(--navy); background: var(--surface); border: 1px solid var(--line); padding: 3px 0; }
.h2x-sc i { font-style: normal; padding: 0 3px; color: var(--muted); }
.h2x-cr { display: inline-block; margin-top: 10px; font: 700 13px var(--display); color: var(--navy); text-decoration: none; } .h2x-cr { padding: 2px 6px; margin-left: -6px; border-radius: 3px; transition: background-color .15s; } .h2x-cr:hover { background: #fdf0d3; }
@media (max-width: 600px) { .h2x-l li { grid-template-columns: minmax(0, 1fr) 54px minmax(0, 1fr); row-gap: 3px; } .h2x-d { grid-column: 1 / -1; text-align: center; font-size: 11px; } .h2x-s b { font-size: 24px; } }
@media (max-width: 380px) { .h2x-b { grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); gap: 8px; } .h2x-s, .h2x-s.a { flex-direction: column; justify-content: start; gap: 2px; text-align: center; } .h2x-s.a { flex-direction: column-reverse; justify-content: end; } }
.fm-u { font: 600 10.5px var(--display); font-style: normal; color: var(--muted); margin-left: 4px; text-transform: uppercase; letter-spacing: .04em; white-space: nowrap; }
.ico { width: 14px; height: 14px; vertical-align: -2px; }
.estado .es-g { display: grid; grid-template-columns: 1fr 1fr; gap: 26px; }
.es-t { min-width: 0; } .es-t h4 { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin: 0 0 8px; font: 700 17px var(--display); }
.es-t h4 a { display: inline-flex; align-items: center; gap: 8px; color: var(--navy); text-decoration: none; }
.es-tag { margin-left: auto; display: inline-flex; gap: 5px; align-items: center; font: 600 11.5px var(--display); text-transform: uppercase; letter-spacing: .04em; color: var(--muted); }
.es-co { margin: 0 0 10px; font-size: 14px; } .es-co span { font: 700 11px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--muted); margin-right: 6px; }
.es-ps { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; margin-bottom: 8px; }
.es-pp { display: grid; padding: 8px 10px; background: var(--surface); border: 1px solid var(--line); min-width: 0; }
.es-pp b { font: 700 22px/1 var(--display); color: var(--navy); } .es-pp span { font: 700 11px var(--display); text-transform: uppercase; letter-spacing: .04em; color: var(--muted); margin-top: 3px; }
.es-pp small { font-size: 12px; color: var(--fg); margin-top: 2px; }
.es-pp.on { border-color: var(--navy); box-shadow: inset 0 3px 0 var(--navy); }
.es-e { margin: 0 0 6px; font-size: 14px; }
.es-cp { list-style: none; margin: 0 0 10px; padding: 0; display: grid; gap: 4px; }
.es-cp li { margin: 0 !important; display: grid; grid-template-columns: auto 1fr; column-gap: 8px; padding: 5px 8px; border-left: 3px solid var(--navy); background: #f6f8fa; font-size: 13px; }
.es-cp li.si { border-left-color: var(--good); } .es-cp li.no { border-left-color: var(--bad); }
.es-cp span { font: 700 11px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--muted); align-self: center; }
.es-cp b { font: 700 14px var(--display); } .es-cp small { grid-column: 1 / -1; color: var(--muted); font-size: 12px; }
.es-f { margin: 0 0 10px; padding-left: 18px; display: grid; gap: 4px; } .es-f li { font-size: 14px; line-height: 1.45; }
.es-t h5 { margin: 12px 0 6px; font: 700 12.5px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--navy); }
.es-t h5 small { font-weight: 500; text-transform: none; letter-spacing: 0; color: var(--muted); }
.es-l { list-style: none; margin: 0; padding: 0; display: grid; }
.es-l li { display: grid; grid-template-columns: 22px 18px 74px minmax(0, 1fr) auto 40px; gap: 8px; align-items: center; padding: 6px 0; border-bottom: 1px solid #edf0f3; font-size: 13.5px; }
.es-l .fr { width: 20px; height: 20px; display: grid; place-items: center; font: 700 11px var(--display); color: #fff; }
.ek-v { color: var(--navy); display: grid; place-items: center; }
.ek-c { font: 700 10px var(--display); text-transform: uppercase; letter-spacing: .02em; color: var(--muted); white-space: nowrap; overflow: visible; }   /* «Champions» entera, sin «CHAMPI…» (20/12/2026) */
.es-l li.otra .ek-c { color: #8a5a00; }
.ek-r { display: flex; align-items: center; gap: 6px; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
a.ek-r { color: inherit; text-decoration: none; justify-self: start; max-width: 100%; }
.ek-s { font: 700 14px var(--display); white-space: nowrap; } .ek-s small { font-weight: 500; color: var(--muted); }
.ek-d { font-size: 12px; color: var(--muted); text-align: right; }
.bj2 { margin-top: 12px; } .bj2-g { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
.bj2 h5 { display: flex; align-items: center; gap: 6px; margin: 0 0 6px; font: 700 13px var(--display); color: var(--navy); }
.bjt { min-width: 0; } .bjt h5 { display: flex; align-items: center; gap: 6px; margin: 0 0 6px; font: 700 13px var(--display); text-transform: uppercase; letter-spacing: .03em; color: var(--navy); }
.bjt ul { margin: 0; padding: 0; list-style: none; display: grid; gap: 6px; }
.bjt li { position: relative; padding-left: 14px; display: grid; gap: 1px; font-size: 14px; line-height: 1.3; }
.bjt li::before { content: ""; position: absolute; left: 0; top: .5em; width: 6px; height: 6px; border-radius: 50%; background: var(--bad); }
.bjap { margin: 16px 0 0; display: flex; flex-wrap: wrap; align-items: baseline; gap: 3px 7px; font-size: 13.5px; line-height: 1.35; }
.bjap i { flex: none; display: inline-grid; place-items: center; width: 13px; height: 13px; border-radius: 50% !important; background: #f0b23e; transform: translateY(1px); } .bjap i::before { content: "!"; color: #12263a; font: 700 11px/1 var(--display); }
.bjap small { font: 700 11px var(--cond, var(--display)); letter-spacing: .06em; text-transform: uppercase; color: #8a6a00; }
.bjap span { min-width: 0; text-align: left; } .bjap b { font-weight: 600; }
.bjt li b { font-weight: 600; } .bjt li b .pl { font: inherit; } .bjt li span { font-size: 12.5px; color: var(--muted); } .bjt-0 { margin: 0; font-size: 13px; color: var(--muted); }
.bj-a { display: grid; gap: 12px; }
.bj-f { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px 16px; }
/* bajas en tarjetas (14/12/2026): icono de lo que tiene, motivo debajo y la vuelta prevista en etiqueta ámbar */
.bjt h5 { display: flex; align-items: center; gap: 8px; margin: 0 0 8px; padding-bottom: 6px; border-bottom: 2px solid var(--navy); font: 700 14px var(--display); text-transform: uppercase; letter-spacing: .03em; color: var(--navy); }
.bjt h5 .bjn { margin-left: auto; font: 400 24px/1 var(--titular, var(--display)); font-style: normal; color: #c98a12; }
.bjt ul { gap: 8px; }
.bjt li.bjc { display: grid; grid-template-columns: 30px minmax(0, 1fr); align-items: center; gap: 4px 10px; padding: 9px 10px; background: #f4f6f9; border-radius: 6px; font-size: 14px;
  animation: bjIn .4s cubic-bezier(.2,.8,.2,1) backwards; animation-delay: calc(var(--i, 0) * 60ms); }
.bjt li.bjc::before { content: none; }
.bjt li.bjc .bjc-t { display: grid; gap: 2px; min-width: 0; }
.bjt li.bjc b { font: 700 14.5px var(--display); color: var(--navy); }
.bjt li.bjc .bjc-t > span { font-size: 12.5px; line-height: 1.35; color: #4f5b67; text-align: justify; hyphens: auto; -webkit-hyphens: auto; }
.bji { width: 30px; height: 30px; border-radius: 50%; display: grid; place-items: center; background: #e3e8ee; position: relative; }
.bjc.ls .bji { background: #c0392b; border-radius: 50% !important; } .bjc.ls .bji::before, .bjc.ls .bji::after { content: ""; position: absolute; background: #fff; border-radius: 1px; }
.bjc.ls .bji::before { width: 14px; height: 4px; } .bjc.ls .bji::after { width: 4px; height: 14px; }
.bjc.rj .bji { background: #7d2318; border-radius: 50% !important; } .bjc.rj .bji::before { content: "S"; color: #fff; font: 700 15px/1 var(--display); }
.bjc.ot .bji::before { content: ""; width: 12px; height: 3px; border-radius: 2px; background: #5b6b7b; }
.bjv { font-style: normal; text-align: center; background: #fdecc8; color: var(--navy); border-radius: 4px; padding: 3px 7px 4px; font: 700 12px/1.15 var(--display); box-shadow: inset 0 -2px 0 #e0a030; white-space: nowrap; }
.bjv small { display: block; font: 600 9.5px var(--display); text-transform: uppercase; letter-spacing: .05em; color: #6b4a08; }
.st-pl-d .bjt li.bjc { padding-left: 10px; } .st-pl-d .bjt li.bjc span { text-align: left; }
.bjt li.bjc .bjv { grid-column: 2; justify-self: start; } .bjt li.bjc b, .bjt li.bjc b a { text-align: left; } .bjt li.bjc .bji { align-self: start; margin-top: 2px; }
@keyframes bjIn { from { opacity: 0; transform: translateY(6px); } }
@media (prefers-reduced-motion: reduce) { .bjt li.bjc { animation: none; } }
.cl-tabs { display: inline-flex; border: 1px solid var(--navy); margin-bottom: 10px; max-width: 100%; }
.cl-tabs button { border: 0; background: var(--surface); color: var(--navy); padding: 7px 12px; font: 700 12.5px var(--display); text-transform: uppercase; letter-spacing: .03em; cursor: pointer; }
.cl-tabs button + button { border-left: 1px solid var(--line); } .cl-tabs button[aria-pressed="true"] { background: var(--navy); color: #fff; }
.cl-t td, .cl-t th { text-align: center; padding: 6px 8px; } .cl-t td.l, .cl-t th.l { text-align: left; }
.cl-t tr.me td { background: #e6eef8; font-weight: 700; }
.cl-t a.cl-tm { display: inline-flex; align-items: center; gap: 7px; color: inherit; text-decoration: none; border-radius: 4px; transition: background .15s; }
.cl-t a.cl-tm:hover { background: rgba(18,38,58,.06); } .cl-t td.l .mvp { margin-left: 6px; }
.cl-fo { white-space: nowrap; } .cl-fo i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin: 0 1px; vertical-align: middle; background: #c3cad2; }
.cl-fo i.w { background: #2e7d4f; } .cl-fo i.d { background: #a3adb8; } .cl-fo i.l { background: #c62828; }
.cl-fo i:first-child { outline: 1.5px solid #f0b23e; outline-offset: 1px; }
.cl-ley .lz { display: inline-block; width: 10px; height: 10px; margin: 0 4px 0 10px; vertical-align: -1px; } .cl-ley .lz:first-child { margin-left: 0; }
.cl-ley .z1 { background: #1e7a3c; } .cl-ley .z2 { background: #1f5fae; } .cl-ley .z3 { background: #c62828; } .cl-t tr.z1 td:first-child { box-shadow: inset 3px 0 0 #1e7a3c; }
.cl-t tr.z2 td:first-child { box-shadow: inset 3px 0 0 #1f5fae; } .cl-t tr.z3 td:first-child { box-shadow: inset 3px 0 0 #c62828; }
.ftab[data-ft="clasif"] > .panel, .ftab > .estado { min-width: 0; }
/* la tabla de la ficha se ordena por cualquier columna al pulsar su cabecera (18/12/2026) */
.ftab[data-ft="clasif"] { grid-template-columns: minmax(0, 1fr); }
@media (max-width: 760px) { .cl-t th.cl-so button { padding: 6px 2px; } .cl-t th.cl-so:not(.on) button::after { content: none; } }
.cl-t th.cl-so { padding: 0; }
.cl-t th.cl-so button { all: unset; box-sizing: border-box; display: block; width: 100%; min-height: 34px; padding: 6px 6px; cursor: pointer; text-align: center; font: inherit; color: inherit; }
.cl-t th.cl-so button:hover, .cl-t th.cl-so button:focus-visible { background: rgba(240,178,62,.25); }
.cl-t th.cl-so button::after { content: "↕"; margin-left: 2px; font-size: .8em; opacity: .45; }
.cl-t th.cl-so.on button { background: #f0b23e; color: #12263a; }
.cl-t th.cl-so[aria-sort=descending] button::after { content: "▼"; opacity: 1; } .cl-t th.cl-so[aria-sort=ascending] button::after { content: "▲"; opacity: 1; }
.cl-t.cl-anim tbody tr { animation: esPop .3s ease-out backwards; animation-delay: calc(min(var(--i, 0), 22) * 18ms); }
@media (prefers-reduced-motion: reduce) { .cl-t.cl-anim tbody tr { animation: none; } }
@media (max-width: 600px) { .cl-t .cl-fo, .cl-t .cl-fo-h { display: none; } }
@media (max-width: 600px) { .cl-t th:nth-child(7), .cl-t td:nth-child(7), .cl-t th:nth-child(8), .cl-t td:nth-child(8) { display: none; }
  .cl-t td, .cl-t th { padding: 6px 5px; } }
/* móvil: la tabla cabe entera con los puntos a la vista (la rejilla del bloque crecía con la tabla y se salía) */
.ftab[data-ft="clasif"] .panel { grid-template-columns: minmax(0, 1fr); } .ftab[data-ft="clasif"] .clasif { min-width: 0; }
@media (max-width: 420px) { .cl-t td, .cl-t th { padding: 6px 3px; } .cl-t th.cl-so button { padding: 6px 1px; }
  .cl-t td.l .mvp { margin-left: 3px; } .cl-t a.cl-tm { gap: 5px; } }
@media (max-width: 380px) { .cl-t td.l .mvp { padding: 1px 3px; font-size: 10px; } .cl-t td.l .mvp.eq { display: none; }
  .cl-t td, .cl-t th { padding: 6px 2px; } }
@media (max-width: 760px) { .estado .es-g, .bj2-g { grid-template-columns: 1fr; } .es-l li { grid-template-columns: 22px 18px 62px minmax(0, 1fr) auto; } .ek-d { display: none; } }
/* «Cómo llegan» en formato Pizarra (opción A de los bocetos, 10/12/2026, «que esté todo bien encuadrado»): cabecera azul
   por equipo, los tres puestos en casillas iguales con la que toca en azul, empates y Copa en la misma línea y la lista
   apretada. Las dos columnas comparten filas (subgrid), así cada bloque empieza a la misma altura en los dos equipos y
   los resultados caen en la misma columna. */
.estado .es-g { grid-template-rows: repeat(5, auto) 1fr; column-gap: 22px; row-gap: 0; }
.estado .es-t { display: grid; grid-row: span 6; grid-template-rows: subgrid; grid-template-columns: auto minmax(0, 1fr); column-gap: 8px; align-content: start; }
.estado .es-t > * { grid-column: 1 / -1; min-width: 0; }
.estado .es-t > h4 { grid-row: 1; margin: 0 0 10px; background: var(--navy); padding: 10px 12px; font: 400 19px/1 var(--titular, "Anton", sans-serif);
  text-transform: uppercase; letter-spacing: .03em; box-shadow: inset 0 -3px 0 #f0b23e; flex-wrap: nowrap; }
.estado .es-t > h4 a { color: #fff; gap: 10px; min-width: 0; } .estado .es-t > h4 .cr { width: 28px !important; height: 28px !important; flex: none; }
.estado .es-tag { color: #ffd28a; font-size: 11px; letter-spacing: .07em; white-space: nowrap; }
.estado .es-ps { grid-row: 2; gap: 6px; margin: 0 0 10px; }
.estado .es-pp { background: #f1f4f7; border: 0; padding: 10px 12px 11px; align-content: start; }
.estado .es-pp b { font: 700 30px/1 var(--display); color: var(--navy); letter-spacing: -.01em; }
.estado .es-pp span { color: #4f5b67; margin-top: 5px; }
.estado .es-pp small { color: #2a3642; font-size: 12px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.estado .es-pp.on { background: var(--navy); box-shadow: inset 0 -4px 0 #f0b23e; }
.estado .es-pp.on b { color: #fff; } .estado .es-pp.on span { color: #ffd28a; } .estado .es-pp.on small { color: #dbe6f0; }
.estado .es-e { grid-row: 3; grid-column: 1; align-self: stretch; margin: 0 0 10px; background: #f1f4f7; padding: 7px 14px; display: flex; align-items: center; gap: 5px;
  white-space: nowrap; font: 500 13.5px var(--body); color: #2a3642; }
.estado .es-e:not(:has(+ .es-cp)) { grid-column: 1 / -1; }
.estado .es-e b { font: 700 22px/1 var(--display); color: var(--navy); }
.estado .es-cp { grid-row: 3; grid-column: 2; align-self: stretch; margin: 0 0 10px; }
.estado .es-ps + .es-cp { grid-column: 1 / -1; }
.estado .es-cp li { border-left: 0; background: #f1f4f7; box-shadow: inset 4px 0 0 var(--navy); padding: 7px 10px 7px 14px; height: 100%; align-content: center; }
.estado .es-cp li.si { box-shadow: inset 4px 0 0 var(--good); } .estado .es-cp li.no { box-shadow: inset 4px 0 0 var(--bad); }
.estado .es-cp small { color: #4f5b67; }
.estado .es-f { grid-row: 4; list-style: none; padding-left: 0; margin: 0 0 4px; align-content: start; }
.estado .es-f li { position: relative; padding-left: 16px; }
.estado .es-f li::before { content: ""; position: absolute; left: 0; top: .5em; width: 7px; height: 7px; background: #f0b23e; transform: skewX(-14deg); }
.estado .es-t > h5 { grid-row: 5; align-self: end; margin: 12px 0 6px; font: 400 15px/1 var(--titular, "Anton", sans-serif); letter-spacing: .03em;
  display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; }
.estado .es-t > h5 small { font: 500 11.5px var(--body); color: #5b6875; }
.estado .es-lw { grid-row: 6; align-self: start; }
.estado .es-l li[hidden] { display: none; }
.estado .es-l li.es-mas.entra { animation: esPop .25s ease-out backwards; }
.estado .es-vm { display: block; width: 100%; min-height: 40px; margin-top: 6px; border: 0; background: #f1f4f7; color: var(--navy); cursor: pointer;
  font: 700 12.5px/1 var(--display); letter-spacing: .06em; text-transform: uppercase; box-shadow: inset 0 -2px 0 #f0b23e; transition: background .15s; }
.estado .es-vm:hover, .estado .es-vm:focus-visible { background: #e3e9ef; }
.estado .es-t > button.es-ub { display: none !important; }
@media (max-width: 760px) {   /* P18: los últimos partidos de cada equipo, plegados en el móvil */
  html body .estado .es-t > button.es-ub { display: inline-flex !important; grid-row: 5; justify-self: start; margin: 12px 0 0; }
  .estado .es-t > h5 { display: none; }
  .estado .es-t:not(.es-ub-on) > .es-lw { display: none; }
  .estado .es-t.es-ub-on > .es-lw { margin-top: 10px; animation: esPop .25s ease-out backwards; }
}
.estado .es-vm::after { content: " ▾"; } .estado .es-vm[aria-expanded=true]::after { content: " ▴"; }
.estado .es-l li { grid-template-columns: 20px 16px 64px minmax(0, 1fr) 48px 40px; min-height: 34px; padding: 4px 4px; font-size: 13.5px; }
.estado .es-l .ek-c { white-space: normal; line-height: 1.2; }   /* «Europa League» en dos líneas, sin pisar el escudo */
.estado .es-l .fr { width: 18px; height: 18px; font-size: 10.5px; }
.estado .es-l .ek-s { font: 400 16px/1 var(--titular, "Anton", sans-serif); color: var(--navy); letter-spacing: .02em; text-align: right; }
.estado .es-l .ek-s small { display: block; margin-top: 2px; font: 500 10px var(--body); color: #5b6875; letter-spacing: 0; }
/* tocar 4G, 3E o 1P enseña contra quién fue (opción A de los bocetos, 18/12/2026) */
.estado .es-pp small { display: flex; flex-wrap: wrap; align-items: center; gap: 4px; white-space: normal; overflow: visible; margin-top: 4px; }
.estado .es-lt { border: 0; font: 700 12.5px/1 var(--display); padding: 5px 6px; min-height: 28px; min-width: 32px; cursor: pointer; background: rgba(18,38,58,.08);
  color: inherit; transition: background .15s, transform .15s; }
.estado .es-lt:hover { transform: scale(1.06); } .estado .es-lt:focus-visible { outline: 2px solid #f0b23e; outline-offset: 1px; }
.estado .es-lt.G { box-shadow: inset 0 -2px 0 #2f7d4a; } .estado .es-lt.E { box-shadow: inset 0 -2px 0 #8a96a3; } .estado .es-lt.P { box-shadow: inset 0 -2px 0 #c0392b; }
.estado .es-pp.on .es-lt { background: rgba(255,255,255,.14); }
.estado .es-ps .es-lt[aria-expanded=true] { background: #f0b23e; color: #12263a; }
.estado .es-lt0 { font: 700 12.5px/1 var(--display); font-style: normal; padding: 5px 4px; opacity: .55; }
.estado .es-gl { font-style: normal; font: 500 11.5px/1.25 var(--body); color: var(--muted); flex-basis: 100%; margin-top: 2px; } .estado .es-pp.on .es-gl { color: #b3c1d0; } .estado .es-pp .es-gl span { font: inherit; text-transform: none; letter-spacing: 0; color: inherit; margin: 0; white-space: nowrap; }
.estado .es-ps { align-content: start; align-items: start; }
@media (max-width: 760px) {
  .estado .es-pp small { gap: 3px; } .estado .es-lt { min-width: 25px; padding: 5px 3px; min-height: 30px; font-size: 12px; }
  .estado .es-gl { font-size: 10.5px; }
}
.estado .es-pop { grid-column: 1 / -1; background: #12263a; color: #fff; padding: 10px 12px 8px; position: relative; margin-top: 4px; }
.estado .es-pop::before { content: ""; position: absolute; top: -6px; left: var(--x, 30px); border: 7px solid transparent; border-top: 0; border-bottom-color: #12263a; }
.estado .es-pop.entra { animation: esPop .22s ease-out backwards; }
@keyframes esPop { from { opacity: 0; transform: translateY(-4px); } }
.estado .es-pop h6 { margin: 0 0 6px; font: 700 11px/1 var(--display); letter-spacing: .08em; text-transform: uppercase; color: #ffd28a; }
.estado .es-mt { display: grid; grid-template-columns: 20px minmax(0, 1fr) 16px auto 40px; gap: 8px; align-items: center; min-height: 32px; padding: 3px 4px;
  color: #fff; text-decoration: none; transition: background .15s; }
.estado .es-mt[hidden] { display: none; }
.estado .es-mt:hover, .estado .es-mt:focus-visible { background: rgba(255,255,255,.1); }
.estado .es-mt > span:not(.es-mv) { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 600; }
.estado .es-mv { width: 14px; height: 14px; background: #ffd28a; -webkit-mask: var(--es-ico) center / contain no-repeat; mask: var(--es-ico) center / contain no-repeat; }
.estado .es-mt[data-v=c] { --es-ico: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Cpath d='M2 7.5 8 2.5l6 5V14H10v-4H6v4H2z'/%3E%3C/svg%3E"); }
.estado .es-mt[data-v=f] { --es-ico: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Cpath d='M15 8.6v-1.3L9.4 4.2V1.6C9.4.9 8.8.4 8 .4s-1.4.5-1.4 1.2v2.6L1 7.3v1.3l5.6-1.6v3.5L5 11.6v1.1l3-.8 3 .8v-1.1l-1.6-1.1V7z'/%3E%3C/svg%3E"); }
.estado .es-pop.sv .es-mv { visibility: hidden; }
.estado .es-mt b { font: 400 17px/1 var(--titular, "Anton", sans-serif); letter-spacing: .02em; text-align: right; }
.estado .es-mt small { font-size: 12px; color: #c9d6e2; text-align: right; }
@media (prefers-reduced-motion: reduce) { .estado .es-pop.entra, .estado .es-l li.es-mas.entra { animation: none; } .estado .es-lt:hover { transform: none; } }
@media (max-width: 760px) {
  .estado .es-g { grid-template-rows: none; row-gap: 22px; }
  .estado .es-t { grid-row: auto; grid-template-rows: none; }
  .estado .es-t > * { grid-row: auto !important; }
  .estado .es-e, .estado .es-cp { grid-column: 1 / -1; }
  .estado .es-e { margin-bottom: 6px; padding: 6px 12px; }
  .estado .es-pp { padding: 9px 8px 10px; } .estado .es-pp b { font-size: 26px; } .estado .es-pp small { font-size: 11px; }
  .estado .es-l li { grid-template-columns: 20px 16px 60px minmax(0, 1fr) 46px; }
}
/* lista de partidos en formato «Suave fina» (opción G, elegida el 10/12/2026 tras tres tandas de bocetos; sustituye al
   «Marcador» del 9/12): en espejo, fila baja, racha en cuadritos sin letras (nada de puntos redondos: no le gustan) con el
   último junto al escudo, y los tres porcentajes en casillas claras con el favorito sobre ámbar claro */
.fxs > .fx { grid-template-columns: 64px minmax(0, 1fr) 156px minmax(0, 1fr); gap: 12px; padding: 0 16px 0 0; min-height: 50px; }
.fxs > .fx .tm { align-self: stretch; display: grid; place-content: center; justify-items: center; background: #f1f4f7;
  font: 400 17px/1 var(--titular, "Anton", sans-serif); color: var(--navy); letter-spacing: .02em; }
.fxs > .fx .nm { gap: 5px; }
.fxs > .fx .nm b { font: 400 16px/1.35 var(--titular, "Anton", sans-serif); color: var(--navy); text-transform: uppercase; letter-spacing: .02em; padding-top: 0; }
.fxs > .fx .tq > .cr { width: 28px; height: 28px; transition: transform .15s; }
@media (hover: hover) { .fxs > .fx:hover .tq > .cr { transform: scale(1.08); } }
.fxs > .fx .fm { align-items: center; gap: 3px; }
.fxs > .fx .fm i { width: 8px; height: 8px; font-size: 0; line-height: 0; opacity: .85; margin: 0; }
.fxs > .fx .fm i.ult { width: 10px; height: 10px; opacity: 1; margin: 0 2px; box-shadow: 0 0 0 1.5px #fff, 0 0 0 2.5px var(--navy); }
.fxs > .fx .ox { border: 0; gap: 3px; }
.fxs > .fx .ox .o { padding: 3px 0 4px; font: 700 13px var(--display); color: #4f5b67; background: #f3f5f8; border: 0; }
.fxs > .fx .ox .o small { font: 500 10px var(--body); color: #5b6875; }
.fxs > .fx .ox .o.on, .fxs > .fx .ox .o.on.f1, .fxs > .fx .ox .o.on.f2, .fxs > .fx .ox .o.on.f3 { background: #fdecc8; color: var(--navy); box-shadow: inset 0 -2px 0 #e0a030; }
.fxs > .fx .ox .o.on small { color: #6b4a08; font-weight: 700; }
.fxs > .fx .mid .sc { display: inline-flex; align-items: center; gap: 2px; font: 400 21px/1 var(--titular, "Anton", sans-serif); color: #fff; background: var(--navy);
  padding: 5px 12px 6px; box-shadow: inset 0 -3px 0 #f0b23e; letter-spacing: .02em; }
.fxs > .fx .mid .sc i { color: #f0b23e; padding: 0 5px; }
@media (max-width: 960px) {
  .fxs > .fx { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); grid-template-areas: "tm tm" "h a" "m m"; gap: 6px 6px; padding: 0 0 10px; min-height: 0; }
  .fxs > .fx .tm { grid-area: tm; padding: 3px; font-size: 15px; } .fxs > .fx .tm .live { display: inline; margin-left: 8px; }
  .fxs > .fx .tq.h { grid-area: h; } .fxs > .fx .tq.a { grid-area: a; } .fxs > .fx .tq { gap: 3px; }
  .fxs > .fx .mid { grid-area: m; justify-self: center; width: min(210px, 100%); }
  .fxs > .fx .nm b { font-size: 15px; } .fxs > .fx .tq > .cr { width: 24px; height: 24px; } }
/* fila compacta en el móvil (aprobada el 14/12/2026): hora, local, marcador o favorito y visitante en una sola línea */
@media (max-width: 600px) {
  html body .fxs > .fx { grid-template-columns: 46px minmax(0, 1fr) auto minmax(0, 1fr); grid-template-areas: "tm h m a"; gap: 7px; padding: 0 8px 0 0; min-height: 50px; align-items: center; }
  html body .fxs > .fx .tm { grid-area: tm; align-self: stretch; padding: 0; font-size: 13.5px; }
  html body .fxs > .fx .tm .live { display: block; margin: 2px 0 0; }
  html body .fxs > .fx .tq { display: flex; align-items: center; gap: 6px; min-width: 0; }
  html body .fxs > .fx .tq.h { grid-area: h; justify-content: flex-end; } html body .fxs > .fx .tq.a { grid-area: a; justify-content: flex-start; }
  html body .fxs > .fx .nm { min-width: 0; display: block; } html body .fxs > .fx .fm { display: none; }
  html body .fxs > .fx .nm b { display: block; font-size: 14px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  html body .fxs > .fx .tq > .cr { width: 20px; height: 20px; flex: none; }
  html body .fxs > .fx .mid { grid-area: m; width: auto; justify-self: center; }
  html body .fxs > .fx .mid .sc { font-size: 16px; padding: 4px 8px 5px; }
  html body .fxs > .fx .ox { display: flex; } html body .fxs > .fx .ox .o:not(.on) { display: none; }
  html body .fxs > .fx .ox .o.on { min-width: 48px; padding: 3px 8px 4px; }
  html body .fxs > .fx .tq { padding-block: 9px; }     /* aire: ni el escudo ni los cuadritos tocan las líneas */
}
/* Bocetos del repaso (9/12/2026, todo en A) */
/* Temporada · Cómo puede acabar la liga: barras de puntos */
.cpl-tras { margin: -4px 0 8px; font: 700 12px var(--display); letter-spacing: .1em; text-transform: uppercase; color: var(--muted); box-shadow: inset 0 -3px 0 #f0b23e; display: inline-block; padding-bottom: 8px; }
.cpl-corta { display: none; } @media (max-width: 760px) { .cpl-larga { display: none; } .cpl-corta { display: inline; } }
.box.cpls { padding: 12px 16px 8px; }
.cpl-k { display: flex; justify-content: center; gap: 18px; font-size: 12.5px; color: var(--muted); margin-bottom: 6px; }
.cpl-k i { display: inline-block; width: 14px; height: 9px; margin-right: 5px; }
.cpl-k .k1, .cpb i.a { background: var(--navy); } .cpl-k .k2, .cpb i.f { background: repeating-linear-gradient(-45deg, #7fa3c6 0 3px, #c4d6e7 3px 6px); }
.cpl { display: grid; grid-template-columns: 22px 22px 170px minmax(0, 1fr) 230px; align-items: center; gap: 8px; padding: 5px 0; border-bottom: 1px solid var(--line); }
.cpl:last-child { border-bottom: 0; } .cpl:hover { background: #f5f8fb; }
.cpl .n { font: 700 12.5px var(--display); color: var(--muted); text-align: right; }
.cpl .cpn { display: grid; min-width: 0; line-height: 1.15; } .cpl .cpn b { font: 500 14px var(--body); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cpl .cpd { font: 600 11.5px var(--display); color: #5a6673; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }   /* P9: «a 7 del 2.º» */
.cpb { position: relative; height: 14px; background: #eef2f6; margin-right: 34px; }
.cpb i { position: absolute; top: 0; bottom: 0; } .cpb i.a { left: 0; }
.cpb em { position: absolute; top: -1px; margin-left: 6px; font: 700 13px/16px var(--display); font-style: normal; color: var(--navy); }
.chs { display: flex; gap: 4px; justify-content: flex-end; flex-wrap: wrap; }
.ch { font: 700 11px var(--display); text-transform: uppercase; letter-spacing: .04em; padding: 3px 7px; white-space: nowrap; }
.ch.c { background: #f0b23e; color: #12263a; } .ch.t { background: #dcebf8; color: #1d4f80; } .ch.d { background: #fbe3e1; color: #8c2219; } .ch.p { background: #ece6f6; color: #4a2f7d; }
@media (prefers-reduced-motion: no-preference) {
  .cpls.mv-on .cpb i.a { animation: cp-crece .9s cubic-bezier(.3,.8,.3,1) backwards; animation-delay: calc(var(--i, 0) * 30ms + 100ms); transform-origin: left; }
  .cpls.mv-on .cpb i.f { animation: cp-crece .7s cubic-bezier(.3,.8,.3,1) backwards; animation-delay: calc(var(--i, 0) * 30ms + 650ms); transform-origin: left; }
  .cpls.mv-on .cpb em { animation: mv-up .4s ease backwards; animation-delay: calc(var(--i, 0) * 30ms + 1000ms); } }
@keyframes cp-crece { from { transform: scaleX(0); } }
@media (max-width: 960px) { .cpl { grid-template-columns: 20px 22px 120px minmax(0, 1fr); } .cpl .chs { grid-column: 3 / -1; justify-content: flex-start; } }
@media (max-width: 560px) { .cpl { grid-template-columns: 20px 22px minmax(0, 1fr); } .cpl .cpb { grid-column: 1 / -1; } .cpl .chs { grid-column: 1 / -1; } }
/* Temporada · Goles y forma: el primero en grande */
/* los cuatro bloques a la misma altura (10/12/2026): el subtítulo va siempre debajo del título y cada fila (cabecera, el
   primero, la lista) se alinea con la de al lado */
.tgrid.gls { align-items: stretch; }
.box.gl { padding: 0; overflow: hidden; }
@supports (grid-template-rows: subgrid) { .tgrid.gls > .box.gl { display: grid; grid-row: span 3; grid-template-rows: subgrid; row-gap: 0; } }
.box.gl h4 { margin: 0; background: var(--navy); color: #fff; font: 400 17px/1.1 var(--titular, "Anton", sans-serif); text-transform: uppercase; letter-spacing: .02em;
  padding: 10px 14px 9px; border-bottom: 4px solid #f0b23e; }
.box.gl.mal h4 { border-bottom-color: #e0574a; }
.box.gl h4 { flex-wrap: wrap; row-gap: 2px; align-content: center; }
.box.gl h4 small { display: block; flex-basis: 100%; padding-left: 18px; font: 500 12px var(--body); color: #b9c7d4; text-transform: none; letter-spacing: 0; }
.gl-1 { display: flex; align-items: center; gap: 12px; padding: 14px; background: linear-gradient(135deg, #fff5e0, #fff); border-bottom: 1px solid var(--line);
  color: inherit; text-decoration: none; transition: background-color .15s; }
.box.gl.mal .gl-1 { background: linear-gradient(135deg, #fdeceb, #fff); }
.gl-1 .cr { transition: transform .2s; } .gl-1:hover .cr { transform: scale(1.08); }
.gl-1 > span { min-width: 0; } .gl-1 b { display: block; font: 700 15px var(--display); color: var(--navy); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } .gl-1 em { display: block; font: 400 40px/1 var(--titular, "Anton", sans-serif); font-style: normal; color: var(--navy); }
.box.gl ol { list-style: none; margin: 0; padding: 4px 0 8px; }
.box.gl li { display: grid; grid-template-columns: 20px 20px minmax(0, 1fr) auto; gap: 6px; align-items: center; padding: 5px 14px; font-size: 13.5px; border-bottom: 1px solid #edf0f3; }
.box.gl li:last-child { border-bottom: 0; } .box.gl li .n { color: var(--muted); font-size: 12px; }
.box.gl li b { font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } .box.gl li em { font: 700 15px var(--display); font-style: normal; color: var(--navy); }
/* Estadísticas · Equipos: «por partido» debajo del nombre de la columna */
th small.st-pp { display: block; margin-top: 1px; font: 500 9.5px/1.1 var(--display); letter-spacing: .02em; text-transform: none; opacity: .78; white-space: nowrap; }
/* Jornada · apercibidos de toda la liga (18/12/2026) */
.apc .apc-t { display: grid; grid-template-columns: minmax(0, 1fr); gap: 4px; padding: 8px 12px; border-bottom: 1px solid #edf0f3; }
.apc a.apc-e { display: inline-flex; align-items: center; gap: 8px; color: inherit; text-decoration: none; justify-self: start; border-radius: 3px; transition: background-color .15s; }
.apc a.apc-e:hover { background: #eef2f6; } .apc a.apc-e b { font: 700 14px var(--display); color: var(--navy); }
.apc .apc-t > small { font-size: 12px; color: var(--muted); }
.apc .apc-js { display: flex; flex-wrap: wrap; gap: 5px; }
.apc .apc-j { display: inline-flex; align-items: center; gap: 5px; padding: 3px 8px 3px 6px; background: #fff7e3; font-size: 13px; }
.apc .apc-j::before { content: "!"; display: grid; place-items: center; width: 13px; height: 13px; background: #f0b23e; color: #12263a; font: 700 11px/1 var(--display); border-radius: 50%; flex: none; }
.apc .apc-n { margin: 0; padding: 8px 12px 10px; font-size: 12.5px; color: var(--muted); text-align: justify; }
/* Jornada · Pichichi y Asistencias: el líder en grande */
.ld1 .ld-top { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: 12px; padding: 14px 14px; color: #fff; text-decoration: none;
  background: linear-gradient(135deg, #12263a, #1f3e5c); transition: filter .15s; }
.ld1 .ld-top:hover { filter: brightness(1.12); }
.ld1 .ld-cr { width: 58px; height: 58px; display: grid; place-items: center; background: #fff; border-radius: 50%; box-shadow: 0 0 0 3px #f0b23e; }
.ld1 .ld-nm b { display: block; font: 400 20px/1.1 var(--titular, "Anton", sans-serif); text-transform: uppercase; letter-spacing: .02em; color: #fff; }
.ld1 .ld-nm small { font-size: 12.5px; color: #c9d6e2; }
.ld1 .ld-v { font: 400 42px/1 var(--titular, "Anton", sans-serif); color: #f0b23e; text-align: right; }
.ld1 .ld-v small { display: block; font: 700 10.5px var(--display); letter-spacing: .1em; color: #c9d6e2; text-transform: uppercase; margin-top: 2px; }
/* Ficha · Claves en números: anillos */
.claves .rgs { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; padding: 6px 0 14px; }
.rng { position: relative; display: grid; justify-items: center; text-align: center; gap: 6px; }
.rng svg { width: 88px; height: 88px; transform: rotate(-90deg); } .rng circle { fill: none; stroke-width: 9; }
.rng .bg { stroke: #e6ebf0; } .rng .fg { stroke: var(--navy); stroke-dasharray: var(--L); stroke-dashoffset: var(--o); }
.rng b { position: absolute; top: 27px; left: 0; right: 0; font: 400 27px/1 var(--titular, "Anton", sans-serif); color: var(--navy); } .rng b small { font-size: 14px; }
.rng > span { font: 700 11.5px/1.25 var(--display); text-transform: uppercase; letter-spacing: .04em; color: var(--muted); }
.claves .xg { padding: 12px 0; border-top: 1px solid var(--line); display: grid; gap: 8px; }
.xg-k { font: 700 11.5px var(--display); text-transform: uppercase; letter-spacing: .1em; color: var(--muted); }
.xg-r { display: grid; grid-template-columns: 26px 110px minmax(0, 1fr) 36px; align-items: center; gap: 8px; }
.xg-r b { font: 700 14px var(--display); color: var(--navy); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.xg-b { position: relative; height: 12px; background: #eef2f6; } .xg-b i { position: absolute; left: 0; top: 0; bottom: 0; box-shadow: inset 0 0 0 1px rgba(18,38,58,.15); }
.xg-r em { font: 400 20px/1 var(--titular, "Anton", sans-serif); font-style: normal; color: var(--navy); text-align: right; }
.claves .pb-foot.mk { border-top: 1px solid var(--line); display: grid; grid-template-columns: minmax(0, 1fr); gap: 8px; padding: 12px 0 2px; }
.claves .mk3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
.claves .mk3 > div { display: grid; justify-items: center; gap: 3px; padding: 9px 4px 8px; background: var(--surface-2, #f1f4f8); }
.claves .mk3 b { font: 400 25px/1 var(--titular, "Anton", sans-serif); color: var(--navy); white-space: nowrap; } .claves .mk3 span { font: 700 12px var(--display); color: var(--muted); }
@media (prefers-reduced-motion: no-preference) {
  .rng .fg { animation: rg-llena 1.2s cubic-bezier(.3,.8,.3,1) backwards .25s; }
  .rng:nth-child(2) .fg { animation-delay: .35s; } .rng:nth-child(3) .fg { animation-delay: .45s; } .rng:nth-child(4) .fg { animation-delay: .55s; }
  .xg-b i { animation: cp-crece 1s cubic-bezier(.3,.8,.3,1) backwards .5s; transform-origin: left; } }
@keyframes rg-llena { from { stroke-dashoffset: var(--L); } }
@media (max-width: 560px) { .claves .rgs { grid-template-columns: repeat(2, minmax(0, 1fr)); row-gap: 14px; } .xg-r { grid-template-columns: 26px 90px minmax(0, 1fr) 34px; } }
"""

VST_PITCH = ("<svg class='vst-pitch' viewBox='0 0 420 240' aria-hidden='true'><g fill='none' stroke='currentColor' stroke-width='2'>"
             "<rect x='10' y='10' width='400' height='220'/><line x1='210' y1='10' x2='210' y2='230'/><circle cx='210' cy='120' r='46'/>"
             "<circle cx='210' cy='120' r='3' fill='currentColor'/><rect x='10' y='62' width='64' height='116'/><rect x='10' y='94' width='22' height='52'/>"
             "<rect x='346' y='62' width='64' height='116'/><rect x='388' y='94' width='22' height='52'/>"
             "<path d='M74 92 A30 30 0 0 1 74 148'/><path d='M346 92 A30 30 0 0 0 346 148'/></g></svg>")


def vstage(kicker: str, title: str, cifras=(), extra: str = "", wide: bool = False, cls: str = "", tid: str = "") -> str:
    """Franja de cabecera de una pestaña. `title` admite <b> para la palabra destacada; `cifras` son (valor, texto)."""
    # (valor, texto) o (valor, texto, html): el tercero, ya escapado, sustituye al texto (un nombre enlazado a su ficha)
    n = "".join(f"<div><b>{c[0]}</b><span>{c[2] if len(c) > 2 else html.escape(c[1])}</span></div>" for c in cifras if c[0] not in (None, ""))
    return (f"<header class='vst{' vst-w' if wide else ''}{(' ' + cls) if cls else ''}'>{VST_PITCH}<div class='vst-in'>"
            f"<span class='vst-k'><i class='vst-dot'></i>{html.escape(kicker)}</span>"
            + (f"<div class='vst-x'>{extra}</div>" if extra else "")
            + f"<h1 class='vst-t'{f' id={chr(34)}{tid}{chr(34)}' if tid else ''}>{title}</h1>"
            + (f"<div class='vst-n'>{n}</div>" if n else "") + "</div></header>")



def team_named(t: str, home: str, away: str) -> str:
    """Cambia «local»/«visitante» por el nombre de cada equipo en un texto."""
    import re as _re
    ca = nombres.con_art   # con su artículo: «de la Real Sociedad», «de Las Palmas», «al Getafe» (11/12/2026)
    t = _re.sub(r"\bdel portero local\b", f"del portero {ca(home, 'de')}", t)
    t = _re.sub(r"\bdel portero visitante\b", f"del portero {ca(away, 'de')}", t)
    t = _re.sub(r"\b(del|al) local\b", lambda m_: ca(home, "de" if m_.group(1).lower() == "del" else "a"), t, flags=_re.I)
    t = _re.sub(r"\b(del|al) visitante\b", lambda m_: ca(away, "de" if m_.group(1).lower() == "del" else "a"), t, flags=_re.I)
    may = lambda x, m_: (x[:1].upper() + x[1:]) if m_.group(1) == "E" else x
    t = _re.sub(r"\b([Ee])l local\b", lambda m_: may(ca(home), m_), t)       # «El local» a principio de frase
    t = _re.sub(r"\b([Ee])l visitante\b", lambda m_: may(ca(away), m_), t)   # sigue con mayúscula
    t = _re.sub(r"\bGana local\b", lambda m_: f"Gana {ca(home)}", t)
    t = _re.sub(r"\bGana visitante\b", lambda m_: f"Gana {ca(away)}", t)
    t = _re.sub(r"\bLocal\b", home, t)
    t = _re.sub(r"\bVisitante\b", away, t)
    # «el gol visitante», «el volumen local», «al equipo local», «la falta de acierto local»: ahí es un adjetivo
    # (texto de previas y crónicas) y se queda como está; solo se cambia cuando nombra al equipo
    def _suelto(pal, nom, t):
        def f(m_):
            prev = _re.findall(r"(\w+)\W*$", t[:m_.start()])
            return m_.group(0) if prev and prev[-1].lower() in _ADJ_LV else nom
        return _re.sub(rf"\b{pal}\b", f, t)
    t = _suelto("local", home, t)
    t = _suelto("visitante", away, t)
    return (t[:1].upper() + t[1:]) if t[:3] in ("el ", "la ") else t


_ADJ_LV = {"como", "gol", "goles", "volumen", "equipo", "acierto", "público", "afición", "campo", "conjunto", "bloque", "juego",
           "plan", "técnico", "entrenador", "banquillo", "estadio", "grada", "once", "dominio", "peligro", "ataque",
           "presión", "empuje", "ritmo", "ventaja", "tanto", "tantos", "remate", "remates", "tiro", "tiros", "portero",
           "defensa", "afición", "hinchada", "club", "vestuario", "lateral", "central", "delantero", "extremo",
           "área", "salida", "portería", "zaga", "medio", "mediocampo", "banda", "costado", "lado", "mitad", "línea",
           "posesión", "parcela", "frente", "retaguardia", "centro", "contra", "contragolpe", "transición", "marcador"}


def named_html(html_: str, home: str, away: str) -> str:
    """Aplica team_named solo al texto visible (no a atributos ni a código)."""
    import re as _re
    parts = _re.split(r"(<script.*?</script>|<style.*?</style>)", html_, flags=_re.S)
    for i in range(0, len(parts), 2):
        parts[i] = _re.sub(r">([^<]+)<", lambda m_: ">" + fem(team_named(m_.group(1), home, away)) + "<", parts[i])
    return "".join(parts)


FEM = ("Real Sociedad",)


def es_decimals(html_: str) -> str:
    """Decimales con coma en todo el texto visible (no toca scripts, estilos ni atributos; 4.024 o 10.000 son miles y se quedan)."""
    import re as _re
    parts = _re.split(r"(<script.*?</script>|<style.*?</style>)", html_, flags=_re.S)
    rx = _re.compile(r"(?<![\d.,])(-?\d+)\.(\d{1,2})(?![\d])")
    for i in range(0, len(parts), 2):
        parts[i] = _re.sub(r">([^<]+)<", lambda m_: ">" + rx.sub(r"\1,\2", m_.group(1)) + "<", parts[i])
    return "".join(parts)


def es_texto(html_: str, flechas: bool = True) -> str:
    """Última pasada por el texto visible de los paneles de liga (10/12/2026). Solo toca nodos de texto, nunca <style>,
    <script> ni atributos: un solo formato de porcentaje («53 %», con espacio fino que no parte la línea), el singular
    tras un 1 («1 punto»), los clubes extranjeros en español («Partizán de Belgrado») y la flecha de los enlaces de paso
    en su propia etiqueta, para que vaya en ámbar."""
    import re as _re
    parts = _re.split(r"(<script.*?</script>|<style.*?</style>)", html_, flags=_re.S)
    pc = _re.compile(r"(?<=\d)[ \u00a0\u202f]?%")
    sing = _re.compile(r"(?<![\d.,\u202f])1 (punto|partido|gol|jornada|victoria|derrota|empate|minuto|tiro|día)(?:s|es)\b")
    ext = sorted(nombres.EXTRANJEROS, key=len, reverse=True)
    ex = _re.compile(r"(?<![\w-])(" + "|".join(_re.escape(k) for k in ext) + r")(?![\w-])") if ext else None

    def txt(t: str) -> str:
        if "%" in t:
            t = pc.sub("\u202f%", t)
        if "1 " in t:
            t = sing.sub(lambda m_: "1 " + m_.group(1), t)
        if ex is not None:
            t = ex.sub(lambda m_: nombres.EXTRANJEROS[m_.group(1)], t)
        return t
    # un marcador dentro de una frase no se parte en dos líneas («1-» / «0»); fuera de SVG, opciones y títulos
    marc = _re.compile(r"(?<![\w\-.,/])(\d{1,2}-\d{1,2})(?![\w\-/])")
    nomarc = _re.compile(r"(<svg\b.*?</svg>|<textarea\b.*?</textarea>|<option\b.*?</option>|<title>.*?</title>|<span class=\"nw\">.*?</span>)", _re.S)
    def marcadores(h: str) -> str:
        segs = nomarc.split(h)
        for j in range(0, len(segs), 2):
            segs[j] = _re.sub(r">([^<]+)<", lambda m_: ">" + (marc.sub(r'<span class="nw">\1</span>', m_.group(1)) if " " in m_.group(1) else m_.group(1)) + "<", segs[j])
        return "".join(segs)
    for i in range(0, len(parts), 2):
        h = _re.sub(r">([^<]+)<", lambda m_: ">" + txt(m_.group(1)) + "<", parts[i])
        h = _re.sub(r"(\d)<small>%", "\\1<small>\u202f%", h)       # «53<small>%</small>» de los anillos y las casillas
        h = marcadores(h)
        if flechas:     # la Portada y Liga F llevan sus flechas con su propio estilo
            h = _re.sub(r"([ \u00a0])→(\s*</(?:a|button|span)>)", r'\1<i class="fl">→</i>\2', h)
            h = _re.sub(r"(<(?:a|button)\b[^>]*>\s*)←([ \u00a0])", r'\1<i class="fl">←</i>\2', h)
        parts[i] = h
    return "".join(parts)


def fem(t: str) -> str:
    """Artículo femenino para los equipos que lo llevan («de la Real Sociedad», no «del Real Sociedad»)."""
    for n in FEM:
        t = t.replace(f"del {n}", f"de la {n}").replace(f"al {n}", f"a la {n}").replace(f"el {n}", f"la {n}").replace(f"El {n}", f"La {n}")
    return t


def safe_card(x, home: str, away: str, mid: str = "", with_input: bool = True, href: str = "") -> str:
    """Tarjeta de una selección «segura»: qué es, probabilidad en barra, cuota mínima frente a la de mercado
    y si compensa. «Local»/«visitante» se cambian por el nombre del equipo."""
    import re as _re
    from . import crests
    cat, sel = _casa_parts(x.market, x.outcome, home, away)
    if not cat:     # «Más de 2,5 goles»: la categoría es el total
        cat, sel = "Total de goles" if "goles" in sel else "", sel
    # 20/12/2026 (C8): la cuota de cada apuesta en etiqueta sobre ámbar claro, como el billete de la página Apuestas
    _o = getattr(x, "odds", None)
    cuota_et = (f"<span class='sc-cu'><small>Cuota{'' if getattr(x, 'odds_src', 'real') == 'real' else ' estimada'}</small> <strong>{_c(float(_o))}</strong></span>"
                if _o is not None and _o == _o else f"<span>{nivel_p(x.prob)}</span>")
    who = (f"<span class='sc-m'>{crests.img(home, 18)}{e(home)} – {e(away)}{crests.img(away, 18)}</span>" if href else "")
    tag_ = "a" if href else "div"
    hr_ = f" href='{e(href)}'" if href else ""
    return (f"<{tag_} class='sc-card{' lk' if href else ''}'{hr_}>{who}<div class='sc-top'><span class='sc-cat'>{e(cat)}</span></div>"
            f"<b class='sc-sel'>{e(sel)}</b>"
            f"<div class='sc-g'><i style='width:{100 * float(x.prob):.0f}%'></i>{cuota_et}</div>"
            f"</{tag_}>")


def _sel_parts(market, outcome, home: str, away: str) -> tuple[str, str]:
    """(categoría, selección) con los nombres de los equipos en vez de «local»/«visitante»."""
    lab = _sel_label(market, outcome)
    named = lambda t: team_named(t, home, away)
    cat, sel = (lab.split(": ", 1) + [""])[:2] if ": " in lab else ("", lab)
    sel = named(sel) or lab
    cat = named(cat)
    if sel == "Sí" and cat:
        sel, cat = cat, "Sí"
    elif sel == "No" and cat:
        eq = next((x for x in (home, away) if x and cat.startswith(x + " ")), None)
        sel, cat = (cat.replace(eq, eq + " no", 1) if eq else "No: " + cat[:1].lower() + cat[1:]), "No"
    return ("" if cat in ("Sí", "No") else cat), sel


def _casa_parts(market, outcome, home: str, away: str) -> tuple[str, str]:
    """(mercado, selección) con el vocabulario de las casas de apuestas: «Ambos marcan: Sí», «Doble oportunidad: Betis o
    empate», «Empate apuesta no válida: Betis», «Hándicap asiático: Racing +1,5». Lo pidió el usuario el 12/12/2026 («que
    las apuestas sean con vocabulario de las casas de apuestas, tipo “ambos marcan” y no “marcan los dos”»). El mercado va
    vacío cuando la selección se lee sola («Más de 2,5 goles»)."""
    import re as _re
    # 21/12/2026: en las apuestas va el nombre corto, el de las listas («Sanse», «Sporting»), no el oficial
    H, A = (nombres.corto(home) if home else "Local"), (nombres.corto(away) if away else "Visitante")
    k, o = str(market), str(outcome)
    eq = lambda c: {"1": H, "2": A, "X": "Empate", "L": H, "V": A}.get(c, c)
    sino = lambda: "Sí" if o in ("sí", "si", "Sí") else "No"
    parte = lambda d: f"{d}.ª parte"
    if k == "1X2":
        return "Resultado final", eq(o)
    if k == "DOBLE":
        return "Doble oportunidad", {"1X": f"{H} o empate", "X2": f"{A} o empate", "12": f"{H} o {A}"}.get(o, o)
    if k == "DNB":
        return "Empate apuesta no válida", eq(o)
    if k == "MARGEN":
        if o == "X":
            return "Margen de victoria", "Empate"
        n = o[1:]
        return "Margen de victoria", f"{eq(o[0])} por {'3 o más' if n == '3+' else n}"
    m = _re.match(r"HCP_([LV])([+-])(\d+)\.5$", k)
    if m:
        side, sg, n = m.groups()
        if o == "no":   # «Racing +1,5: No» es lo mismo que «Betis -1,5»
            side, sg = ("V" if side == "L" else "L"), ("-" if sg == "+" else "+")
        return "Hándicap asiático", f"{eq(side)}\u00a0{sg}{n},5"   # espacio duro: la línea no se queda sola en el renglón de abajo (21/12/2026)
    m = _re.match(r"(H1_|H2_)?TOT(\d+)\.5$", k)
    if m:
        txt = f"{'Más' if o == 'más' else 'Menos'} de {m[2]},5 goles"
        return "", txt + (f" en la {parte(m[1][1])}" if m[1] else "")
    m = _re.match(r"([LV])_TOT(\d+)\.5$", k)
    if m:
        return f"Goles {nombres.con_art(eq(m[1]), 'de')}", f"{'Más' if o == 'más' else 'Menos'} de {m[2]},5"
    if k == "BTTS":
        return "Ambos marcan", sino()
    if k in ("BTTS_H1", "BTTS_H2"):
        return f"Ambos marcan en la {parte(k[-1])}", sino()
    if k == "EXACTOS":
        return "Goles exactos", "6 o más" if o == "6+" else o
    if k == "PAR":
        return "Goles par o impar", "Par" if o == "par" else "Impar"
    if k in ("CS_L", "CS_V"):
        return f"Portería a cero {eq(k[-1])}", sino()
    if k in ("WTN_L", "WTN_V"):
        return f"{eq(k[-1])} gana sin encajar", sino()
    if k in ("GANA_AMBAS_L", "GANA_AMBAS_V"):
        return f"{eq(k[-1])} gana las dos partes", sino()
    if k in ("L_AMBAS", "V_AMBAS"):
        return f"{eq(k[0])} marca en las dos partes", sino()
    if k == "HT_1X2":
        return "Resultado al descanso", eq(o)
    if k == "H2_1X2":
        return f"Resultado de la {parte(2)}", eq(o)
    if k == "HT_FT":
        a, b = (o.split("/") + [""])[:2]
        return "Descanso/Final", f"{eq(a)}/{eq(b)}"
    if k == "MITAD":
        return "Mitad con más goles", {"1ª": parte(1), "2ª": parte(2), "igual": "Igual"}.get(o, o)
    if k == "PG":
        return "Primer gol", {"0": "Sin goles"}.get(o, eq(o))
    if k in ("PG15", "PG30"):
        return f"Gol antes del minuto {16 if k == 'PG15' else 31}", sino()
    if k == "PG2T":
        return f"Primer gol en la {parte(2)}", sino()
    if k in ("PG_L30", "PG_V30"):
        return f"{eq(k[3])} marca primero antes del 31'", sino()
    if k == "MARCADOR":
        return "Resultado exacto", "Otro resultado" if o == "otro" else o
    if k == "ROJA":
        return "Tarjeta roja en el partido", sino()
    m = _re.match(r"([12])_Y_(BTTS|MAS15|MAS25|MENOS35)$", k)
    if m:
        extra = {"BTTS": "ambos marcan", "MAS15": "más de 1,5 goles", "MAS25": "más de 2,5 goles", "MENOS35": "menos de 3,5 goles"}[m[2]]
        return f"{eq(m[1])} y {extra}", sino()
    m = _re.match(r"(1X|X2)_Y_(MAS15|MENOS35)$", k)
    if m:
        extra = {"MAS15": "más de 1,5 goles", "MENOS35": "menos de 3,5 goles"}[m[2]]
        return f"{eq(m[1].replace('X', ''))} o empate y {extra}", sino()
    if k == "BTTS_Y_MAS25":
        return "Ambos marcan y más de 2,5 goles", sino()
    if k == "NOBTTS_Y_MENOS25":
        return "Ambos marcan (No) y menos de 2,5 goles", sino()
    m = _re.match(r"POS_([LV])(\d+)\.5$", k)
    if m:
        return f"Posesión {nombres.con_art(eq(m[1]), 'de')}", f"{'Más' if o == 'más' else 'Menos'} del {m[2]},5 %"
    # Córners, tarjetas, tiros, tiros a puerta, faltas, fueras de juego y paradas: «Córners del Betis: Más de 4,5»,
    # «Córners totales: Más de 9,5», «Más córners: Racing».
    lab = _sel_label(k, o)
    cat, sel = (lab.split(": ", 1) + [""])[:2] if ": " in lab else ("", lab)
    cat = _re.sub(r"\s[\d,]+( %)?$", "", cat)
    cat = team_named(cat, H, A)
    sel = {"Local": H, "Visitante": A, "Igual": "Empate"}.get(sel, team_named(sel, H, A))
    return cat, sel.replace("ª parte", ".ª parte").replace("..ª", ".ª")


def _casa(market, outcome, home: str = "", away: str = "") -> str:
    cat, sel = _casa_parts(market, outcome, home, away)
    return f"{cat}: {sel}" if cat else sel


def _sel_text(market, outcome, home: str, away: str) -> str:
    """La selección tal como la escribe una casa de apuestas (ver _casa_parts)."""
    try:
        return _casa(market, outcome, home, away)
    except Exception:
        return team_named(_sel_label(market, outcome), home, away)


def _sel_label(market, outcome):
    return mk.label(market, outcome) if market in mk.BY_KEY else f"Hándicap asiático {outcome}"


def _lab_v(r, t) -> str:
    """Etiqueta de una apuesta con valor dicha como en el resto de la web (no «Ambos marcan y más de 2,5: Sí»)."""
    try:
        if getattr(r, "market", None) in mk.BY_KEY:
            return _sel_text(r.market, r.outcome, t.home, t.away)
    except Exception:
        pass
    return str(r.label)


def pron_summary(cm: pd.DataFrame, rows: pd.DataFrame | None) -> list[dict]:
    """Pronósticos resumidos de un partido por jugar (rango por estadística, opción más probable por mercado)."""
    if cm.empty:
        return []
    raw = {(a, b): v for a, b, v in zip(cm.market, cm.outcome, cm.prob_raw)}
    probs = {(a, b): v for a, b, v in zip(cm.market, cm.outcome, cm.prob) if a in mk.BY_KEY}
    try:
        lh = -np.log(max(raw[("L_TOT0.5", "menos")], 1e-9)); la = -np.log(max(raw[("V_TOT0.5", "menos")], 1e-9))
    except KeyError:
        lh = la = np.nan
    stats = {}
    if rows is not None and not rows.empty:
        for mdl in ("ml", "blend"):
            g = rows[rows.model == mdl]
            E = dict(zip(g[g.market == "EXP"].outcome, g[g.market == "EXP"].value))
            D = dict(zip(g[g.market == "DISP"].outcome, g[g.market == "DISP"].value))
            for k in ("hs", "as", "hst", "ast", "hc", "ac", "hcards", "acards", "fouls", "hoff", "aoff", "hsav", "asav", "hposs"):
                if k in E:
                    stats[k] = (E[k], D.get(k, stats.get(k, (0, 0))[1]))
    return mk.predictions_summary(probs, None, lh, la, stats)


def cifras_previstas_html(r, ps: list[dict], E: dict) -> str:
    """«Cifras previstas» de Todos los mercados (21/12/2026, aprobado por el usuario; antes «Estadísticas previstas» con nueve cajas de
    barras de rango): la misma pieza que «El partido en cifras» de la ficha jugada (filas en espejo con la barra partida y el color
    de cada club), pero con las medias esperadas. Debajo de cada cifra, en gris, el margen amplio que daba el bloque viejo. Los goles
    son los de «Goles previstos» de «Claves en números»; las faltas solo están en total y van en una línea aparte. Solo salen las
    filas de las que hay dato (Segunda no rellena nada)."""
    RG = {x["nombre"]: x for x in (ps or []) if x.get("tipo") == "rango"}
    E = E or {}
    f1 = lambda v: f"{v:.1f}".replace(".", ",")
    f0 = lambda v: f"{v:.0f}"
    ok = lambda v: v is not None and v == v

    def fila(lab, a, b, fmt, na=None, nb=None, ra=None, rb=None):
        if not (ok(a) and ok(b)) or (a + b) <= 0:
            return ""
        tot = a + b
        rg = lambda x: (f"<em class='cr-rg'>{x['lo']} a {x['hi']}</em>" if x and x["lo"] < x["hi"] else "")
        return (f"<div class='cmp-r'><span class='va{' w' if a > b else ''}'>{fmt(a)}{rg(ra)}</span><span class='bars'>"
                f"<i class='ba' style='width:{100 * a / tot:.0f}%'></i><i class='bb' style='width:{100 * b / tot:.0f}%'></i></span>"
                f"<span class='vb{' w' if b > a else ''}'>{fmt(b)}{rg(rb)}</span><small>{e(lab)}</small></div>")

    def par(lab, ka, kb, na, nb, fmt=f1):
        a, b = E.get(ka), E.get(kb)
        ra, rb = RG.get(na), RG.get(nb)
        if not ok(a) and ra:
            a = ra["media"]
        if not ok(b) and rb:
            b = rb["media"]
        return fila(lab, a, b, fmt, ra=ra, rb=rb)

    hp = E.get("hposs")
    if not ok(hp) and RG.get("Posesión del local (%)"):
        hp = RG["Posesión del local (%)"]["media"]
    rp = RG.get("Posesión del local (%)")
    rpa = {**rp, "lo": 100 - rp["hi"], "hi": 100 - rp["lo"]} if rp else None
    filas = [par("Goles", "home_goals", "away_goals", "Goles del local", "Goles del visitante"),
             par("Tiros", "hs", "as", "Tiros del local", "Tiros del visitante"),
             par("Tiros a puerta", "hst", "ast", "Tiros a puerta del local", "Tiros a puerta del visitante"),
             fila("Posesión %", hp, 100 - hp if ok(hp) else None, f0, ra=rp, rb=rpa),
             par("Córners", "hc", "ac", "Córners del local", "Córners del visitante"),
             par("Tarjetas", "hcards", "acards", "Tarjetas del local", "Tarjetas del visitante"),
             par("Fueras de juego", "hoff", "aoff", "Fueras de juego del local", "Fueras de juego del visitante"),
             par("Paradas", "hsav", "asav", "Paradas del portero local", "Paradas del portero visitante")]
    filas = [x for x in filas if x]
    if not filas:
        return ""
    # 20/12/2026 (C32): bajo la fila de tarjetas, el árbitro designado (pulsable) y sus tarjetas por partido frente a la media de la liga
    try:
        ref_ = _fx._contexto(r).get("arbitro")
        if ref_:
            tc = _arb.tarjetas(ref_, MATCHES_REF.get("m")) if MATCHES_REF.get("m") is not None else None
            fa_ = lambda v: f"{v:.1f}".replace(".", ",")
            linea = (f"<p class='cr-arb'><span>Árbitro designado</span> <b>{_arb.arb_a(ref_)}</b>"
                     + (f" <em>{fa_(tc[1])} tarjetas por partido; la media de la liga, {fa_(tc[2])}</em>" if tc and tc[0] >= 3 else "") + "</p>")
            filas = [x + linea if "<small>Tarjetas</small>" in x else x for x in filas]
    except Exception as ex:
        print(f"[aviso] árbitro de las cifras previstas ({r.home}-{r.away}): {ex}")
    k = (len(filas) + 1) // 2
    cols = "".join(f"<div class='cr-col'>{''.join(c)}</div>" for c in (filas[:k], filas[k:]) if c)
    fl = RG.get("Faltas totales")
    fv = E.get("fouls")
    if not ok(fv) and fl:
        fv = fl["media"]
    falt = ""
    if ok(fv):
        falt = (f"<p class='cr-fl'>Faltas entre los dos · <b>{f1(fv)}</b>"
                + (f" <span>(lo normal, de {fl['lo']} a {fl['hi']})</span>" if fl and fl["lo"] < fl["hi"] else "") + "</p>")
    return (f"<div class='panel cmp cr-p' style='{cc_style(r.home, r.away)}'><h3>Cifras previstas</h3>"
            f"<div class='cmp-grid'>{cmp_head(r.home, r.away)}{cols}</div>{falt}"
            "<p class='note cr-leg'>Debajo de cada cifra, entre qué valores suele quedar.</p></div>")


def previsto_real_html(r, E: dict, poss=None) -> str:
    """Lo previsto frente a lo real (P20, 21/12/2026, aprobado): la pieza de «El partido en cifras» (filas en espejo con la barra
    partida y el color de cada club) con lo que pasó y, debajo de cada cifra, en gris, lo que habíamos previsto antes del partido.
    Las faltas solo se prevén en total y van en una línea aparte. Solo salen las filas de las que hay dato real. Devuelve el
    cuerpo (sin título ni panel): lo envuelve la pestaña Crónica y análisis."""
    E = E or {}
    f1 = lambda v: f"{v:.1f}".replace(".", ",")
    f0 = lambda v: f"{v:.0f}"
    ok = lambda v: v is not None and v == v
    g = lambda c: None if pd.isna(getattr(r, c, np.nan)) else int(getattr(r, c))

    def fila(lab, a, b, ea, eb, fmt, pf):
        if not (ok(a) and ok(b)) or (a + b) <= 0:
            return ""
        tot = a + b
        pv = lambda x: (f"<em class='cr-rg'>previsto {pf(x)}</em>" if ok(x) else "")
        return (f"<div class='cmp-r'><span class='va{' w' if a > b else ''}'>{fmt(a)}{pv(ea)}</span><span class='bars'>"
                f"<i class='ba' style='width:{100 * a / tot:.0f}%'></i><i class='bb' style='width:{100 * b / tot:.0f}%'></i></span>"
                f"<span class='vb{' w' if b > a else ''}'>{fmt(b)}{pv(eb)}</span><small>{e(lab)}</small></div>")

    hp = ap = None
    if poss:
        hp, ap = poss
    elif ok(getattr(r, "hposs", None)):
        hp, ap = float(r.hposs), 100 - float(r.hposs)
    eh = E.get("hposs")
    ya, yb = g("hy"), g("ay")
    cards = lambda y, rr: ((y or 0) + (rr or 0)) if y is not None else None
    filas = [fila("Goles", int(r.fthg), int(r.ftag), E.get("home_goals"), E.get("away_goals"), f0, f1),
             fila("Posesión %", hp, ap, eh, (100 - eh) if ok(eh) else None, f0, f0),
             fila("Tiros", g("hs"), g("as_"), E.get("hs"), E.get("as"), f0, f1),
             fila("Tiros a puerta", g("hst"), g("ast"), E.get("hst"), E.get("ast"), f0, f1),
             fila("Córners", g("hc"), g("ac"), E.get("hc"), E.get("ac"), f0, f1),
             fila("Tarjetas", cards(ya, g("hr")), cards(yb, g("ar")), E.get("hcards"), E.get("acards"), f0, f1)]
    filas = [x for x in filas if x]
    if not filas:
        return ""
    k = (len(filas) + 1) // 2
    cols = "".join(f"<div class='cr-col'>{''.join(c)}</div>" for c in (filas[:k], filas[k:]) if c)
    fh, fa = g("hf"), g("af")
    falt = ""
    if fh is not None and fa is not None:
        falt = (f"<p class='cr-fl'>Faltas entre los dos · <b>{fh + fa}</b>"
                + (f" <span>(previstas {f1(E['fouls'])})</span>" if ok(E.get("fouls")) and E.get("fouls") else "") + "</p>")
    return (f"<div class='cmp-grid'>{cmp_head(r.home, r.away)}{cols}</div>{falt}"
            "<p class='note cr-leg'>Debajo de cada cifra, lo que habíamos previsto antes del partido.</p>")


def _nm_mk(n: str) -> str:
    """Nombre de un mercado como lo escriben las casas de apuestas («Ambos marcan», «Empate apuesta no válida»; pedido el
    12/12/2026). Solo lo que se enseña: la etiqueta de origen se queda igual, porque con ella se reconocen las apuestas
    apuntadas en Interno."""
    n = str(n).replace("Empate no válido", "Empate apuesta no válida").replace("Total goles", "Total de goles")
    return n.replace("ª parte", ".ª parte").replace("..ª", ".ª")


def _punto_vis(s: str, na: str, nb: str) -> str:
    """Punto de la evaluación de la lectura dicho como se habla («El Atlético tira tanto o más que el Betis»). Solo cambia
    lo que se enseña: el texto guardado sigue igual, porque con él se apuntan las causas de los fallos."""
    for t, o in ((na, nb), (nb, na)):
        s = s.replace(f"Posesión de {t} ~", f"Posesión {nombres.del_(t)}: en torno al ")
        s = s.replace(f"Tiros de {t} ~", f"Tiros {nombres.del_(t)}: se esperaban ")
        if s == f"{t} tira tanto o más que {o}":
            s = f"{nombres.el(t, True)} tira tanto o más que {nombres.el(o)}"
    s = re.sub(r" ~(?=\d)", ": en torno a ", s)     # «Faltas … en campo rival ~7,0» → «…: en torno a 7»
    return nombres.sin_cero(s)


def _sel_vis(s) -> str:
    """Etiqueta guardada de una selección dicha como en el resto de la web: «Córners totales: Más de 7,5» (no «Córners
    totales 7,5: Más de 7,5») y «1.ª parte». Solo cambia lo que se enseña."""
    return re.sub(r" (\d+,5)( %)?: (Más|Menos) de \1(?![\d,])", r": \3 de \1\2", _nm_mk(s))


def condensed_html(ps: list[dict]) -> str:
    """Un pronóstico por mercado, en tarjetas por grupo con su probabilidad en barra."""
    others = [x for x in ps if x["tipo"] != "rango"]
    groups = {}
    for x in others:
        groups.setdefault(x["grupo"], []).append(x)
    cards = []
    for gname, xs in groups.items():
        rows = "".join(f"<div class='pr-r'><span class='pr-n'>{e(_nm_mk(x['nombre']))}</span><b class='pr-s'>{e(_nm_mk(x['texto']))}</b>"
                       f"<span class='pr-b'><i style='width:{100 * x['prob']:.0f}%'></i></span><em>{pct(x['prob'])}</em></div>" for x in xs)
        cards.append(f"<div class='pr-card'><h4 class='an-h'>{e(gname)}</h4>{rows}</div>")
    return f"<div class='pr-grid'>{''.join(cards)}</div>"


def all_markets_html(cm: pd.DataFrame) -> str:
    d = {(a, b): v for a, b, v in zip(cm.market, cm.outcome, cm.prob)}
    parts, group = [], None
    for m in mk.CATALOG:
        if (m.key, m.outcomes[0][0]) not in d:
            continue
        if m.group != group:
            if group is not None:
                parts.append("</div>")
            group = m.group
            parts.append(f"<div class='mk-group'><h4>{e(group)}</h4>")
        best = max(d[(m.key, c)] for c, _, _ in m.outcomes)
        opts = " ".join(f"<span class='{'hi' if d[(m.key, c)] == best else ''}'>{e(_nm_mk(lab))} <b>{pct(d[(m.key, c)])}</b></span>"
                        for c, lab, _ in m.outcomes)
        tag = "" if mk.in_bet365(m.key) else " <span class='nd' title='Poco habitual en las casas'>*</span>"
        parts.append(f"<div class='mk-row'><span>{e(_nm_mk(m.name))}{tag}</span><span class='opts'>{opts}</span></div>")
    parts.append("</div><p class='note'>* Poco habitual en las casas de apuestas.</p>")   # una nota, no un aviso en cada fila (12/12/2026)
    return "".join(parts)


def _num(v):
    try:
        v = float(v)
        return None if np.isnan(v) else v
    except (TypeError, ValueError):
        return None


MATCHES_REF: dict = {"m": None}   # partidos de la liga para las fichas (lo fija build_report)


def form_html(matches: pd.DataFrame, r, solo_h2h: bool = False) -> str:
    """Últimos 5 resultados de cada equipo en liga y últimos 5 enfrentamientos directos (antes del partido)."""
    pl = matches[matches.played & (matches.date < r.date)]
    if pl.empty:
        return ""

    def res(x, team):
        gf, ga = (x.fthg, x.ftag) if x.home == team else (x.ftag, x.fthg)
        return "G" if gf > ga else "E" if gf == ga else "P"

    def team_block(team):
        g = pl[(pl.home == team) | (pl.away == team)].sort_values("date").tail(5)
        if g.empty:
            return f"<div class='fmb'><h4 class='an-h'>{e(team)}</h4><p class='note'>Sin partidos previos en la base.</p></div>"
        rs = [res(x, team) for x in g.itertuples()]
        pts = sum(3 if v == "G" else 1 if v == "E" else 0 for v in rs)
        rows = "".join(
            f"<li><span class='fr fr-{res(x, team)}' aria-label='{ {'G': 'ganó', 'E': 'empató', 'P': 'perdió'}[res(x, team)] }'>{res(x, team)}</span>"
            f"<span class='fd'>{x.date:%d/%m/%y}</span><span class='fo'>{'vs' if x.home == team else 'en'} {e(x.away if x.home == team else x.home)}</span>"
            f"<span class='fs'>{int(x.fthg)}-{int(x.ftag)}</span></li>" for x in g.iloc[::-1].itertuples())
        return (f"<div class='fmb'><h4 class='an-h'>{e(team)} <span class='nd'>· {pts} de {3 * len(rs)} puntos en los últimos {len(rs)}</span></h4>"
                f"<ul class='flist'>{rows}</ul></div>")

    h = pl[((pl.home == r.home) & (pl.away == r.away)) | ((pl.home == r.away) & (pl.away == r.home))].sort_values("date").tail(5)
    if h.empty:
        h2h = "<p class='note'>No se han cruzado en Liga en las últimas temporadas.</p>"
    else:
        w = {r.home: 0, r.away: 0, "E": 0}
        for x in h.itertuples():
            v = res(x, r.home)
            w[r.home if v == "G" else r.away if v == "P" else "E"] += 1
        rows = "".join(f"<li><span class='fd'>{x.date:%d/%m/%y}</span><span class='fo'>{e(x.home)} – {e(x.away)}</span>"
                       f"<span class='fs'>{int(x.fthg)}-{int(x.ftag)}</span></li>" for x in h.iloc[::-1].itertuples())
        h2h = (f"<p class='note'>{e(r.home)} {w[r.home]} · empates {w['E']} · {e(r.away)} {w[r.away]}</p><ul class='flist h2h'>{rows}</ul>")
    pm = last_meeting(r.home, r.away, r.match_id)
    last = f"<p class='fm-last'>Último: {meeting_link(pm)}</p>" if pm is not None else ""
    if solo_h2h:
        return h2h_html(pl, r)
    return (f"<div class='panel'><h3>Últimos resultados y cara a cara</h3><div class='fgrid'>{team_block(r.home)}{team_block(r.away)}</div>"
            f"<h4 class='an-h'>Enfrentamientos directos (liga)</h4>{h2h}{last}</div>")


def h2h_html(pl: pd.DataFrame, r, n: int = 6, cron: bool = True) -> str:
    """Cara a cara: balance de victorias con una barra y los últimos enfrentamientos, cada uno con su marcador."""
    from . import crests
    H, A = r.home, r.away
    g = pl[((pl.home == H) & (pl.away == A)) | ((pl.home == A) & (pl.away == H))].sort_values("date")
    if g.empty:
        return f"<div class='panel h2x'><h3>Cara a cara</h3><p class='note'>No se han cruzado en Liga en las últimas temporadas.</p></div>"
    gan = lambda x: x.home if x.fthg > x.ftag else (x.away if x.ftag > x.fthg else None)
    wh = sum(gan(x) == H for x in g.itertuples()); wa = sum(gan(x) == A for x in g.itertuples()); de = len(g) - wh - wa
    w = lambda k: f"flex:{k}"
    ch_, ca_ = colores_partido(H, A)   # el color de cada club, como en el resto de la ficha (antes navy y ámbar: 17/12/2026)
    bal = (f"<div class='h2x-b'><div class='h2x-s h'>{crests.img(H, 30)}<b>{wh}</b><span>{'victoria' if wh == 1 else 'victorias'}</span></div>"
           f"<div class='h2x-s x'><b>{de}</b><span>{'empate' if de == 1 else 'empates'}</span></div>"
           f"<div class='h2x-s a'><span>{'victoria' if wa == 1 else 'victorias'}</span><b>{wa}</b>{crests.img(A, 30)}</div></div>"
           f"<div class='h2x-bar' aria-hidden='true'><i class='h' style='{w(wh)};background:{ch_}'></i><i class='x' style='{w(de)}'></i><i class='a' style='{w(wa)};background:{ca_}'></i></div>"
           f"<p class='h2x-n'>{len(g)} partidos de liga desde {g.iloc[0].date:%Y}</p>")
    rows = []
    for x in g.iloc[::-1].head(n).itertuples():
        wn = gan(x)
        rows.append(f"<li><span class='h2x-d'>{x.date:%d/%m/%y}</span>"
                    f"<span class='h2x-t h{' w' if wn == x.home else ''}'>{e(nombres.corto(x.home))}{crests.img(x.home, 20)}</span>"
                    f"<span class='h2x-sc'>{int(x.fthg)}<i>-</i>{int(x.ftag)}</span>"
                    f"<span class='h2x-t a{' w' if wn == x.away else ''}'>{crests.img(x.away, 20)}{e(nombres.corto(x.away))}</span></li>")
    pm = last_meeting(H, A, r.match_id)
    cr = ""
    if pm is not None:
        lk = meeting_link(pm) if cron else meeting_link_ligero(pm)   # las fichas lejanas no generan crónicas (pesan 1 MB)
        if "href=" in lk:
            import re as _re
            href = _re.search(r"href='([^']+)'", lk).group(1)
            tgt = " target='_blank' rel='noopener'" if href.startswith("http") else ""
            cr = f"<a class='h2x-cr' href='{href}'{tgt}>Crónica del último enfrentamiento →</a>"
    return f"<div class='panel h2x'><h3>Cara a cara</h3>{bal}<ul class='h2x-l'>{''.join(rows)}</ul>{cr}</div>"


def context_html(r) -> str:
    """Árbitro, clima, descanso real, Europa y viaje del partido."""
    g = lambda k: _num(getattr(r, k, None))
    items = []
    ref = getattr(r, "referee", None)
    if isinstance(ref, str) and ref:
        rc = g("ref_cards")
        items.append(f"<li><b>Árbitro</b> {_arb.arb_a(ref)}" + (f" · {rc:.1f} tarjetas por partido".replace(".", ",") if rc else "") + "</li>")
    t, rain, wind = g("wx_temp"), g("wx_rain"), g("wx_wind")
    if t is not None:
        rain_t = "sin lluvia" if not rain or rain < 0.1 else f"lluvia {f'{rain:.1f}'.replace('.', ',')} mm"
        items.append(f"<li><b>Clima</b> {t:.0f} °C · {rain_t} · viento {wind or 0:.0f} km/h</li>")
    for side, name in (("h", r.home), ("a", r.away)):
        rest = g(f"{side}_rest_all")
        if rest is None:
            continue
        bits = [f"{rest:.0f} {'día' if round(rest) == 1 else 'días'} de descanso"]
        if g(f"{side}_prev_euro"):
            bits.append("viene de jugar en Europa")
        if g(f"{side}_next_euro"):
            bits.append("juega en Europa en los próximos días")
        n14, km = g(f"{side}_games14_all"), g(f"{side}_km14")
        km_t = f"{km:,.0f} km".replace(",", ".") if km and km > 300 else ""
        if n14:      # «2 partidos y 479 km en 14 días», sin repetir «en 14 días» (12/12/2026)
            bits.append(f"{n14:.0f} partido{'s' if n14 != 1 else ''}" + (f" y {km_t}" if km_t else "") + " en 14 días")
        elif km_t:
            bits.append(f"{km_t} de viaje en 14 días")
        items.append(f"<li><b>{e(name)}</b> {e(nombres.letra9(' · '.join(bits)))}</li>")   # del uno al nueve en letra
    tk = g("a_travel_km")
    if tk and tk > 50:
        items.append(f"<li><b>Viaje del visitante</b> {tk:,.0f} km</li>".replace(",", "."))
    return "<ul class='ctx'>" + "".join(items) + "</ul>"


_EN_W = set("the of to for on and with after vs vs. is his her their at by from has have was will who what which wins win won "
            "draw game highlights injury goal goals point points salvage transfer rumors news cannot can play without over "
            "into against amid out are be been this that how why when where it its new top".split())
_ES_W = set("el la los las de del que y en un una por para con se su sus al no es lo más sin tras ante sobre pero ya le "
            "gana ganó empate cae vence golea partido jugador baja bajas lesión".split())


def _en_espanol(t: str, fuente: str = "") -> bool:
    """¿El titular está en español? Los de ESPN llegan en inglés y no van en las páginas públicas (10/12/2026)."""
    import re as _re
    w = _re.findall(r"[a-záéíóúñü.']+", str(t).lower())
    en = sum(x.strip(".'") in _EN_W or x in _EN_W for x in w)
    es = sum(x.strip(".'") in _ES_W for x in w)
    if "ESPN" in str(fuente):
        return es > en
    return not (en >= 2 and es == 0)      # la prensa española lleva a veces «vs.» o una palabra suelta en inglés


def news_html(r) -> str:
    try:
        from . import news
    except Exception:
        return ""
    parts = []
    for team in (r.home, r.away):
        w = news.week(team, news.hasta(r.home, r.away), n=30)   # en un partido jugado, hasta el pitido inicial
        if w is not None and not w.empty:
            w = w[[_en_espanol(t_, s_) for t_, s_ in zip(w.title, w.source)]]
        if w is None or w.empty:
            continue
        # 20/12/2026 (C14): el plegable abre como mucho los 10 titulares más recientes de cada equipo; el resto, tras «Ver más»
        w = w.sort_values("date", ascending=False)
        li_ = lambda d_: "".join(
            f"<li><span class='nd'>{e(pd.Timestamp(x.date).strftime('%d/%m'))}</span> "
            + "".join(f"<span class='tag sig'>{e(sg)}</span> " for sg in (x.signals or []))
            + f"{e(x.title)} <span class='nd'>({e(x.source)})</span></li>" for x in d_.itertuples())
        resto = (_pleg(f"Ver {len(w) - 10} más", f"<ul class='news'>{li_(w.iloc[10:])}</ul>") if len(w) > 10 else "")
        parts.append(f"<div class='mk-group'><h4>{e(team)}</h4><ul class='news'>{li_(w.head(10))}</ul>{resto}</div>")
    if not parts:
        return ""
    return _pleg("Ver todas las noticias de la semana", "".join(parts))


def slug(match_id: str) -> str:
    import re as _re
    import unicodedata as _u
    t = "".join(c for c in _u.normalize("NFKD", match_id) if not _u.combining(c))
    return "p-" + _re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-").lower()


def league_switch(current: str) -> str:
    """Pestañas Primera · Segunda · Quiniela (cada una es su propio panel)."""
    return "".join(
        (f'<span class="lg-on" aria-current="page">{name}</span>' if lg == current else
         (f'<a class="lg-off" href="{e(config.PANEL_URLS[lg])}" target="_top">{name}</a>' if config.PANEL_URLS.get(lg) else ""))
        for lg, name in (("h", "Inicio"), ("1", "Primera"), ("2", "Segunda"), ("f", "Liga F"), ("q", "Quiniela")))


def j5_html(J: dict | None, m, titulo: str = "Así fue la jornada", extra: str = "", md: int | None = None, sin_sub: bool = False) -> str:
    """El resumen de una jornada en tarjetas, como en la Portada: cabecera con la jornada en cifras (goles y reparto de
    resultados) y una tarjeta por línea con los escudos de los equipos que nombra y su cifra en grande.
    21/12/2026 (P6): sin resumen guardado (`J` vacío, con `md`) sale la cabecera con las cifras y, debajo, `extra` (las tarjetas
    de cada partido, plegadas): lo que haya, sin historias."""
    from . import crests, jornada_resumen
    ls = jornada_resumen.publico(J) if J else []
    if (not ls and not extra) or m is None:
        return ""
    md = int(J["jornada"]) if J and J.get("jornada") is not None else md
    if md is None:
        return ""
    season = m[m.played].season.max()
    ms = m[m.season == season]
    g = ms[ms.played & (ms.matchday == md)]
    js = ([int(len(g)), int((g.fthg + g.ftag).sum()), int((g.fthg > g.ftag).sum()), int((g.fthg == g.ftag).sum()), int((g.fthg < g.ftag).sum())]
          if len(g) else None)
    tot = int((ms.matchday == md).sum())
    cuantos = f" · {len(g)} de {tot} jugados" if 0 < len(g) < tot else ""   # una jornada a medias no se cuenta como cerrada
    eqs = sorted(set(ms.home))
    tarjetas = (jornada_resumen.tarjetas_html(ls, eqs, lambda t: crests.img(t, 34), e, md=md,
                                              enlaza=lambda l: _enlaza_nombres(l, jornada_resumen.equipos_en(l, eqs))) if ls else "")
    return (f"<article class='j5'><header><div class='j5-tt'><b>{e(titulo)}</b>{'' if sin_sub else f'<span>Jornada {md}{cuantos}</span>'}</div>{jornada_resumen.cifras_html(js)}</header>"
            + (f"<div class='j5-s' tabindex='0'>{tarjetas}</div>" if tarjetas else "") + extra + "</article>")


def cinco_lineas_html(md: int, J_: dict | None = None, R=None) -> str:
    """«Así fue la jornada» de la jornada elegida (21/12/2026, P6: un solo resumen por jornada, en el formato de «Así fue cada
    jornada» de Temporada). Las cifras de la jornada y, si está escrito y revisado (jornada_resumen.py), las historias con los
    equipos y los marcadores en negrita; plegadas dentro, las tarjetas que antes salían en «El balance» (cada partido, de lo más
    llamativo a lo más tranquilo). Sin resumen guardado salen las cifras y las tarjetas, sin historias."""
    from . import jornada_resumen
    m = MATCHES_REF.get("m")
    try:
        J = jornada_resumen.cargar(md, m)
    except Exception:
        J = None
    ls = jornada_resumen.publico(J)
    lec = (J or {}).get("lectura") or ([] if (J or {}).get("estilo") == "futbol" else (J or {}).get("lineas") or [])
    try:
        chips = balance_tarjetas(md, J_) if J_ is not None else ""
    except Exception as ex:
        print(f"[aviso] tarjetas de la jornada {md}: {ex}")
        chips = ""
    extra = ("<div class='j5-pt'><h4 class='an-h'>Los partidos <span class='nd'>· de lo más llamativo a lo más tranquilo</span></h4>"
             f"<div class='np-cs'>{chips}</div></div>") if chips else ""   # 21/12/2026: abierto, sin botón
    out = j5_html(J if ls else None, m, "Así fue la jornada", extra=extra, md=md)
    if lec:      # cómo leímos la jornada: solo en la versión interna
        out += ("<!--INT--><section class='j5b'><h3>Cómo leímos la jornada</h3><p class='j5b-s'>Qué leímos bien y qué no, con las crónicas de sus partidos.</p>"
                f"<ol>{''.join(f'<li>{e(x)}</li>' for x in lec)}</ol></section><!--/INT-->")
    return out


def busca_data_js(matches, page: str = "") -> str:
    """Índice del buscador de la cabecera: equipos de la temporada, el próximo partido y el último jugado de cada
    uno (si tienen ficha en `page`) y jugadores con ficha: [nombre, detalle, destino, escudo, texto de búsqueda]."""
    import re as _re
    from . import crests
    season = str(matches[matches.played].season.max())
    cur = matches[matches.season == season]
    # vista previa de cada equipo (opción A de la 45, 10/12/2026): puesto, puntos y los cinco últimos, el último primero
    pl_ = cur[cur.played].sort_values("date")
    st_ = {}
    for r in pl_.itertuples():
        for t, gf, ga in ((r.home, r.fthg, r.ftag), (r.away, r.ftag, r.fthg)):
            d = st_.setdefault(t, [0, 0, 0, ""])
            d[0] += 3 if gf > ga else (1 if gf == ga else 0); d[1] += int(gf - ga); d[2] += int(gf)
            d[3] = ("G" if gf > ga else ("E" if gf == ga else "P")) + d[3]
    pos_ = {t: i for i, t in enumerate(sorted(st_, key=lambda t: (-st_[t][0], -st_[t][1], -st_[t][2], t)), 1)}
    # el equipo, con el nombre con que lo presenta LaLiga («FC Barcelona»); se encuentra también por el de siempre y el corto
    idx = [[nombres.oficial(t), "Equipo", crests.tslug(t), jugadores._cid(t), f"{nombres.oficial(t)} {t} {nombres.corto(t)}",
            {"p": pos_[t], "pt": st_[t][0], "f": st_[t][3][:5]} if t in st_ else {}] for t in sorted(set(cur.home) | set(cur.away))]
    fichas = set(_re.findall(r'id="(p-[^"]+)"', page))
    cur = cur.assign(fid=[slug(x) + ("-final" if j else "") for x, j in zip(cur.match_id, cur.played)])
    # 21/12/2026: el próximo partido de cada equipo aunque sea de una jornada que aún no ha llegado (su ficha acaba en «-prox»)
    cur = cur.assign(fid=[(f if (j or f in fichas) else f + "-prox") for f, j in zip(cur.fid, cur.played)])
    cur = cur[cur.fid.isin(fichas)].sort_values("date")
    elegidos = {}
    for t in sorted(set(cur.home) | set(cur.away)):
        suyos = cur[(cur.home == t) | (cur.away == t)]
        for sel in (suyos[~suyos.played].head(1), suyos[suyos.played].tail(1)):
            for r in sel.itertuples():
                elegidos[r.fid] = r
    for r in sorted(elegidos.values(), key=lambda r: (bool(r.played), r.date if not r.played else -r.date.value)):
        det = f"Jugado · {int(r.fthg)}-{int(r.ftag)}" if r.played else f"Partido · {pd.Timestamp(r.date):%d/%m}"
        # 13/12/2026: también por el nombre corto y el de LaLiga («barça» no encontraba ningún partido del Barcelona)
        idx.append([f"{nombres.corto(r.home)} – {nombres.corto(r.away)}", det, r.fid, jugadores._cid(r.home),
                    f"{r.home} {r.away} {nombres.corto(r.home)} {nombres.corto(r.away)} {nombres.oficial(r.home)} {nombres.oficial(r.away)}"])
    try:      # árbitros con ficha en el panel (21/12/2026), a su ficha
        from . import arbitro as _ab
        idx += sorted([[n, "Árbitro", _ab.aid(n), "", n] for n in _ab.NOMBRES if f"id='{_ab.aid(n)}'" in page or f'id="{_ab.aid(n)}"' in page],
                      key=lambda r: r[0])
    except Exception:
        pass
    try:      # entrenadores, a su ficha (9/12/2026)
        from . import entrenadores as _en
        from .equipos import ent_id, nombre_entrenador
        E = _en.cargar()
        eq = sorted(set(matches[matches.season == season].home) | set(matches[matches.season == season].away))
        idx += sorted([[nombre_entrenador((E.get(t) or {})["entrenador"]), f"Entrenador · {nombres.corto(t)}", ent_id(t), jugadores._cid(t)]
                       for t in eq if (E.get(t) or {}).get("entrenador") and f"id='{ent_id(t)}'" in page], key=lambda r: r[0])
    except Exception:
        pass
    try:
        J = json.loads((config.REPORTS_DIR / "jugadores" / f"{season}.json").read_text(encoding="utf-8"))["j"]
        def _pv(x):    # goles, asistencias y minutos de esta temporada (o paradas, si es portero)
            tr = (x.get("tr") or [{}])[0]
            if tr.get("t") != season:
                return {}
            return {k: tr[k] for k in ("gol", "asi", "min", "sv") if tr.get(k)}
        idx += sorted(([x["n"], nombres.corto(x["e"]), f"j/{pid}", x.get("c") or "", "", _pv(x)] for pid, x in J.items()), key=lambda r: r[0])
    except (OSError, ValueError, KeyError):
        pass
    return f"<script>window.LAB_BUSCA = {json.dumps(idx, ensure_ascii=False, separators=(',', ':'))};</script>"


BUSCA_JS = r"""
<script>
(() => {   // buscador de la cabecera: equipos, sus partidos, jugadores y entrenadores, sin tildes ni mayúsculas.
           // Lista que se despliega con vista previa (opción A de la 45, 10/12/2026): puesto y racha de cada equipo,
           // goles y minutos de cada jugador; las flechas y Enter funcionan
  const B = window.LAB_BUSCA || [], btn = document.getElementById("sb-b"), p = document.getElementById("sb-p"),
        q = document.getElementById("sb-q"), r = document.getElementById("sb-r");
  if (!btn || !p || !q || !r || !B.length) { if (btn) btn.hidden = true; return; }
  const norm = s => String(s).toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const mil = n => String(n).replace(/\B(?=(\d{3})+$)/g, ".");
  const N = B.map(x => norm(x[4] || x[0]));
  const tipo = x => x[1] === "Equipo" ? "e" : x[2].slice(0, 3) === "ar-" ? "a" : x[2].slice(0, 2) === "p-" ? "p" : x[2].slice(0, 2) === "j/" ? "j" : "n";
  const GRUPO = {e: "Equipos", p: "Partidos", j: "Jugadores", n: "Entrenadores", a: "Árbitros"};
  function marca(txt, t) {     // resalta lo escrito dentro del nombre (sin tener en cuenta tildes)
    const n = norm(txt), k = n.indexOf(t);
    if (k < 0 || !t) return esc(txt);
    return esc(txt.slice(0, k)) + "<mark>" + esc(txt.slice(k, k + t.length)) + "</mark>" + esc(txt.slice(k + t.length));
  }
  function previa(x) {
    const v = x[5] || {};
    if (tipo(x) === "e" && v.p) return `<span class="sb-pv"><em>${v.p}.º</em><small>${v.pt} pts</small><span class="sb-fm">${[...(v.f || "")].map((c, k) => `<i class="${c}${k ? "" : " ult"}">${({G: "V", E: "E", P: "D"})[c] || c}</i>`).join("")}</span></span>`;
    if (tipo(x) === "j") {
      const tx = v.sv ? [`${v.sv} paradas`] : [v.gol ? `${v.gol} gol${v.gol > 1 ? "es" : ""}` : "", v.asi ? `${v.asi} asist.` : ""].filter(Boolean);
      if (v.min) tx.push(`${mil(v.min)} min`);
      return tx.length ? `<span class="sb-pv"><small>${tx.join(" · ")}</small></span>` : "";
    }
    return "";
  }
  let sel = -1;
  function elige(k) {
    const as = [...r.querySelectorAll("a")]; if (!as.length) return;
    sel = (k + as.length) % as.length;
    as.forEach((a, i) => a.classList.toggle("sel", i === sel));
    as[sel].scrollIntoView({block: "nearest"});
  }
  function pinta() {
    const t = norm(q.value.trim()); sel = -1;
    if (t.length < 2) { r.innerHTML = "<li class='sb-n'>Escribe dos letras o más.</li>"; return; }
    const a = [], b = [];
    for (let i = 0; i < B.length; i++) { const k = N[i].indexOf(t); if (k < 0) continue; (k === 0 || N[i][k - 1] === " " ? a : b).push(B[i]); }
    const xs = []; let np = 0;   // hasta diez resultados y, entre ellos, tres partidos como mucho
    for (const x of a.concat(b)) { if (tipo(x) === "p" && ++np > 3) continue; xs.push(x); if (xs.length === 10) break; }
    if (!xs.length) { r.innerHTML = "<li class='sb-n'>No hay ningún equipo, partido, jugador, entrenador ni árbitro con ese nombre.</li>"; return; }
    let html = "", i = 0;
    ["e", "p", "j", "n", "a"].forEach(g => {
      const ys = xs.filter(x => tipo(x) === g); if (!ys.length) return;
      html += `<li class="sb-h">${GRUPO[g]}</li>` + ys.map(x => `<li style="--i:${i++}"><a href="#${x[2]}">${x[3] ? `<i class="cr crx crx-${x[3]}" style="--s:22px" aria-hidden="true"></i>` : "<i class='sb-0'></i>"}`
        + `<span class="sb-tx"><b>${marca(x[0], t)}</b><small>${esc(x[1])}</small></span>${previa(x)}</a></li>`).join("");
    });
    r.innerHTML = html;
  }
  function abre(on) { p.hidden = !on; btn.setAttribute("aria-expanded", String(on)); if (on) { q.value = ""; pinta(); q.focus(); } }
  btn.addEventListener("click", () => abre(p.hidden));
  q.addEventListener("input", pinta);
  q.addEventListener("keydown", ev => {
    if (ev.key === "Escape") { abre(false); btn.focus(); }
    if (ev.key === "ArrowDown" || ev.key === "ArrowUp") { ev.preventDefault(); elige(sel + (ev.key === "ArrowDown" ? 1 : -1) + (sel < 0 && ev.key === "ArrowUp" ? 1 : 0)); }
    if (ev.key === "Enter") { const as = r.querySelectorAll("a"); const a = as[sel >= 0 ? sel : 0]; if (a) a.click(); }
  });
  r.addEventListener("mousemove", ev => { const a = ev.target.closest("a"); if (!a) return; const as = [...r.querySelectorAll("a")]; const k = as.indexOf(a); if (k !== sel) elige(k); });
  r.addEventListener("click", ev => { if (ev.target.closest("a")) abre(false); });
  document.addEventListener("click", ev => { if (!p.hidden && !ev.target.closest(".appbar")) abre(false); });
})();
</script>"""


def appbar_html(current: str, tabs: str = "", buscar: bool = False) -> str:
    """Cabecera común: arriba las secciones del Laboratorio; debajo, si las hay, las pestañas de la sección
    y, si se pide, el buscador de equipos y jugadores (ver BUSCA_JS)."""
    home = config.PANEL_URLS.get("h", "")
    from . import tema as _tema
    icon = _tema.marca_svg()      # la jugada a tiza de «Al Segundo Palo» (17/12/2026)
    brand = (f'<a class="brand" href="{e(home)}" target="_top">{icon}Al Segundo<span>Palo</span></a>' if home and current != "h"
             else f'<a class="brand brand-pt" href="#">{icon}Al Segundo<span>Palo</span></a>' if current == "h"   # en la Portada la barra sale al bajar (ver tema.JS_BARRA)
             else f'<span class="brand">{icon}Al Segundo<span>Palo</span></span>')
    lupa = ('<button type="button" class="sb-b" id="sb-b" aria-expanded="false" aria-controls="sb-p"><svg viewBox="0 0 20 20" aria-hidden="true">'
            '<circle cx="8.5" cy="8.5" r="5.5" fill="none" stroke="currentColor" stroke-width="2"/><line x1="12.8" y1="12.8" x2="18" y2="18" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/></svg>'
            '<span>Buscar</span></button>') if buscar else ""
    panel = ('<div class="sb-p" id="sb-p" hidden><div class="ab-in sb-in"><input type="search" id="sb-q" placeholder="Equipo, jugador o entrenador" '
             'aria-label="Buscar equipo, jugador o entrenador" autocomplete="off"><ul id="sb-r"></ul></div></div>') if buscar else ""
    sub = (f'<div class="ab-sub"><div class="ab-in"><nav class="tabs" aria-label="Apartados">{tabs}</nav>{lupa}</div></div>{panel}' if tabs
           else panel)    # sin pestañas (la Portada, v4 del 18/12/2026): la lupa va en la fila de la marca
    extra = lupa if not tabs else ""
    # accesibilidad (w6, 18/12/2026): salto al contenido para teclado y lectores de pantalla; no se ve hasta que se llega con el tabulador.
    # Va por script y no por #ancla: el hash lo usa el enrutador de fichas.
    salto = ('<a class="skip" href="#contenido">Saltar al contenido</a><script>document.currentScript.previousElementSibling.addEventListener("click",'
             'ev=>{const m=document.getElementById("contenido");if(m){ev.preventDefault();m.focus();m.scrollIntoView();}})</script>'
             '<style>.skip{position:fixed;left:12px;top:-60px;z-index:1000;padding:10px 16px;background:#12263a;color:#fff;'
             'font:700 14px/1.2 var(--body,sans-serif);border-bottom:3px solid #f0b23e;text-decoration:none}.skip:focus{top:10px}'
             '#contenido:focus{outline:none}</style>')
    return (f'{salto}<header class="appbar"><div class="ab-top"><div class="ab-in">{brand}'
            f'<nav class="lg-switch" aria-label="Secciones">{league_switch(current)}</nav>{extra}</div></div>{sub}</header>')


def quiniela_sign(h: float, dr: float, a: float) -> tuple[str, float]:
    """Signo sugerido sin presupuesto: fijo si el favorito pasa del 50 %, si no doble con los dos más probables."""
    ps = {"1": h, "X": dr, "2": a}
    order = sorted(ps, key=lambda k: -ps[k])
    if ps[order[0]] >= 0.5:
        return order[0], ps[order[0]]
    two = sorted(order[:2], key="1X2".index)
    return "".join(two), ps[two[0]] + ps[two[1]]


def quiniela_html() -> str:
    """Tablero de la quiniela (ver quiniela.py): los 15 partidos oficiales, signos y Pleno al 15."""
    from . import quiniela
    try:
        B = quiniela.latest()
    except Exception as ex:
        return f"<p class='note'>Tablero no disponible ({e(str(ex))}).</p>"
    if not B:
        return ("<p class='note'>La lista oficial de la jornada se carga el viernes por la mañana; entonces aparece aquí el "
                "tablero con los 15 partidos, los 4 dobles y el Pleno al 15. Mientras, cada partido de Segunda de abajo lleva "
                "su signo sugerido.</p>")
    rows = []
    for r in B["partidos"]:
        if not r.get("p"):
            rows.append(f"<tr><td>{r['n']}</td><td class='l'>{e(r['local'])} – {e(r['visitante'])}</td>"
                        f"<td colspan='4' class='l nd'>sin pronóstico (no está en nuestras ligas o aún no se ha calculado)</td></tr>")
            continue
        sel = set(r["signo"]) if r["n"] <= 14 else set()
        cells = "".join(f"<td class='{'qs' if k in sel else ''}'>{pct(r['p'][i])}</td>" for i, k in enumerate("1X2"))
        lg = "1ª" if r.get("liga") == "1" else "2ª"
        sign = (f"<b>{e(r['signo'])}</b>" + (" <span class='nd'>doble</span>" if r.get("tipo") == "doble" else "")) if r["n"] <= 14 else "Pleno"
        rows.append(f"<tr><td>{r['n']}</td><td class='l'><span class='chip small'>{lg}</span> {e(r['local'])} – {e(r['visitante'])}</td>"
                    f"{cells}<td class='l'>{sign}</td></tr>")
    A = B["aciertos"]
    al = A.get("al_menos", {})
    n = A.get("n", 14)
    tiles = "".join(f"<div class='stat'><span class='v'>{pct(al.get(k))}</span><span class='l'>{k} o más aciertos</span></div>"
                    for k in sorted(al, reverse=True)[:4] if al.get(k) is not None)
    pl = B.get("pleno")
    pleno = (f"<p class='an-p'><b>Pleno al 15</b> ({e(B['partidos'][14]['local'])} – {e(B['partidos'][14]['visitante'])}): "
             + " · ".join(f"{e(c)} {pct(p)}" for c, p in pl) + "</p>") if pl else ""
    head = f"Jornada {B['jornada']} · " if B.get("jornada") else ""
    return f"""<p class='note'>{head}{B['dobles']} dobles · {B['apuestas']} apuestas · aciertos esperados {A['esperados']:.1f} de {n}
{(' · fuente: <a href="' + e(B['fuente']) + '" target="_blank" rel="noopener">lista oficial</a>') if B.get('fuente') else ''}</p>
<div class="tbl-wrap"><table class="qtab"><thead><tr><th>#</th><th class="l">Partido</th><th>1</th><th>X</th><th>2</th><th class="l">Signo</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div>
<div class="stat-row mini">{tiles}</div>{pleno}
<p class="note">Los dobles van donde más sube la probabilidad de acertar los 14. En verde, los signos jugados.
{('Faltan pronósticos en los partidos ' + ', '.join(map(str, B['faltan'])) + '.') if B.get('faltan') else ''}</p>"""


def bar_html(h: float, dr: float, a: float, home: str = "", away: str = "", mini: bool = False) -> str:
    """Barra 1X2. En la ficha, los porcentajes van debajo (legibles aunque un tramo sea estrecho);
    en la lista, solo se rotula un tramo si cabe."""
    segs = [("h", h, "1"), ("d", dr, "X"), ("a", a, "2")]
    lim = 0.16 if mini else 1.1
    inner = "".join(f'<span class="{k}{"" if v >= lim else " nolab"}" style="width:{100 * v:.1f}%">{pct(v)}</span>' for k, v, _ in segs)
    bar = (f'<span class="bar{" mini" if mini else ""}" role="img" aria-label="1 {pct(h)}, X {pct(dr)}, 2 {pct(a)}">'
           f'{inner}</span>')
    if mini:
        return bar
    names = {"h": home, "d": "Empate", "a": away}
    colors = {"h": "var(--home)", "d": "var(--draw)", "a": "var(--away)"}
    leg = "".join(f'<div style="--c:{colors[k]}"><small>{lab} · {e(names[k])}</small><b>{pct(v)}</b></div>' for k, v, lab in segs)
    return f'{bar}<div class="legend">{leg}</div>'


def gen_html(data: list, gid: str, multi: bool = False, mid: str = "varios", home: str = "", away: str = "",
             pares=None, sin_titulo: bool = False) -> str:
    """Generador «a la carta»: más / menos riesgo o cuota objetivo, con combinadas ya calculadas.
    Cada selección va como [clave, probabilidad, texto]: la clave es la etiqueta del mercado tal cual (la misma que
    llevan los botones de quitar de las combinadas recomendadas) y el texto, lo que se enseña, con el vocabulario de
    las casas y los nombres de los equipos. `pares`: (mercado, resultado) del catálogo del partido."""
    import json as _json
    if not data:
        return ""
    if home and away:
        de = {}
        for m, o in (pares or []):
            if m in mk.BY_KEY:
                de.setdefault(mk.label(m, o), (m, o))
        vis = {}
        def _v(lab):
            if lab not in vis:
                vis[lab] = (_sel_text(*de[lab], home, away) if lab in de
                            else fem(team_named(_sel_vis(lab), home, away)))
            return vis[lab]
        data = [{**t, "o": [{**o, "legs": [[l[0], l[1], _v(l[0])] for l in o["legs"]]} for o in t["o"]]} for t in data]
    js = _json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    what = "de varios partidos" if multi else "de este partido"
    return f"""<div class="gen" data-gen="{gid}" data-mid="{e(mid)}" data-fam="{'multi' if multi else 'crear_apuesta'}">
  {'' if sin_titulo else '<h4 class="an-h">Combinada a la carta</h4>'}
  <p class="note">Elige el riesgo o escribe una cuota y verás la combinada {what} más probable que la paga.</p>
  <div class="gen-ctl">
    <button type="button" data-act="down" aria-label="Menos riesgo">− Menos riesgo</button>
    <label>Cuota <input type="text" inputmode="decimal" pattern="[0-9]+([,.][0-9]+)?" value="2,5" aria-label="Cuota objetivo"></label>
    <button type="button" data-act="up" aria-label="Más riesgo">+ Más riesgo</button>
    <button type="button" data-act="alt">Otra opción</button>
  </div>
  <div class="gen-meter" aria-hidden="true"><i></i></div>
  <div class="gen-out" aria-live="polite"></div>
  <div class="cb-ex"></div>
  <script type="application/json" id="lad-{gid}">{js}</script>
</div>"""


RES_REF: dict = {}
JD: dict = {}   # filas por jornada (por jugar / jugadas) para el navegador de jornadas


def _n(x, d=0):
    return f"{x:.{d}f}"


def form_of(team: str, before, side: str = "h") -> str:
    """Últimos 5 resultados de liga antes de una fecha (G/E/P). El más reciente va junto al escudo y resaltado (9/12/2026):
    a la derecha en el local (escudo a la derecha del nombre) y a la izquierda en el visitante."""
    m = MATCHES_REF.get("m")
    if m is None:
        return ""
    g = m[m.played & ((m.home == team) | (m.away == team)) & (m.date < pd.Timestamp(before))].sort_values("date").tail(5)
    out = []
    for i, x in enumerate(g.itertuples()):
        gf, ga = (x.fthg, x.ftag) if x.home == team else (x.ftag, x.fthg)
        res = "G" if gf > ga else ("E" if gf == ga else "P")
        casa = x.home == team    # 18/12/2026: letra V/E/D y globo con los cinco partidos (tema.fm_i)
        out.append(_tema_fm(res, i == len(g) - 1, len(g) - 1 - i, nombres.corto(x.away if casa else x.home), int(gf), int(ga), casa,
                            f"{x.date:%d/%m}", slug(x.match_id) if x.season == m.season.max() else "",
                            _tema_cid(_crx.img(x.away if casa else x.home, 20))))
    return '<span class="fm">' + "".join(out[::-1] if side == "a" else out) + "</span>"


def _day_label(k) -> str:
    dias = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
    meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
    return f"{dias[k.weekday()]} {k.day} de {meses[k.month - 1]}"


def season_stats(team: str, before) -> dict:
    """Datos de la temporada en curso antes de una fecha: puntos, posición, goles por partido, forma."""
    m = MATCHES_REF.get("m")
    if m is None:
        return {}
    season = m[m.date <= pd.Timestamp(before)].season.max()
    p = m[m.played & (m.season == season) & (m.date < pd.Timestamp(before))]
    st = {}
    for r in p.itertuples():
        for t, gf, ga in ((r.home, r.fthg, r.ftag), (r.away, r.ftag, r.fthg)):
            d = st.setdefault(t, {"pj": 0, "pts": 0, "gf": 0, "ga": 0})
            d["pj"] += 1; d["gf"] += gf; d["ga"] += ga; d["pts"] += 3 if gf > ga else (1 if gf == ga else 0)
    order = sorted(st, key=lambda t: (-st[t]["pts"], -(st[t]["gf"] - st[t]["ga"]), -st[t]["gf"], t))   # mismo desempate en todo el panel
    d = st.get(team)
    if not d:
        return {}
    g = p[(p.home == team) | (p.away == team)].sort_values("date").tail(5)
    f5 = sum(3 if (x.fthg > x.ftag if x.home == team else x.ftag > x.fthg) else (1 if x.fthg == x.ftag else 0) for x in g.itertuples())
    return {"pos": order.index(team) + 1, "pts": d["pts"], "gfpg": d["gf"] / d["pj"], "gapg": d["ga"] / d["pj"], "f5": f5, "n": len(order)}


def _color_barra(t: str) -> str:
    """Color del club para una barra sobre fondo claro: si el primero es blanco o muy claro (Elche, Sevilla), el segundo."""
    from . import crests
    def lum(h):
        try:
            c = [int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        except (ValueError, AttributeError):
            return 1.0
        c = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in c]
        return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]
    k = crests.kit(t)
    for c in (crests.color(t), k[0], k[1]):
        if isinstance(c, str) and c.startswith("#") and len(c) == 7 and lum(c) < .55:
            return c
    return "#12263a"


_GRIS_VIS = "#9aa5b1"


def colores_partido(home: str, away: str) -> tuple[str, str]:
    """Colores de las barras de un partido (opción B, aprobada el 11/12/2026): cada equipo con el de su escudo; si los dos
    se parecen, el visitante en gris."""
    ch, ca = _color_barra(home), _color_barra(away)
    rgb = lambda h: [int(h[i:i + 2], 16) for i in (1, 3, 5)]
    near = lambda x, y: sum((p - q) ** 2 for p, q in zip(rgb(x), rgb(y))) ** .5 < 110
    if near(ch, ca):
        ca = _GRIS_VIS if not near(ch, _GRIS_VIS) else "#c9d2db"
    return ch, ca


def cc_style(home: str, away: str) -> str:
    ch, ca = colores_partido(home, away)
    return f"--ch:{ch};--ca:{ca}"


def cmp_head(home: str, away: str, lh: str = "", la: str = "") -> str:
    """Cabecera de las barras enfrentadas: el color, el escudo y el nombre de cada uno."""
    from . import crests
    lh, la = lh or e(nombres.corto(home)), la or e(nombres.corto(away))
    return (f"<div class='cmp-hd'><span><i class='sw'></i>{crests.img(home, 24)}<b>{lh}</b></span>"
            f"<span class='a'><b>{la}</b>{crests.img(away, 24)}<i class='sw a'></i></span></div>")


def prob_block(home, away, h, dr, a, lh, la, g, scores, odds, top, bar: bool = True) -> str:
    """Bloque principal de la ficha: 1 X 2 con escudos, cifras clave y la apuesta más segura."""
    from . import crests
    if not (h == h):
        return ""
    k = int(np.argmax([h, dr, a]))
    tiles = [("Goles previstos", f"{lh:.1f} – {la:.1f}".replace(".", ",")), ("Más de 2,5 goles", pct(g('TOT2.5', 'más'))),
             ("Ambos marcan", pct(g('BTTS', 'sí'))), ("Más de 9,5 córners", pct(g('C_TOT9.5', 'más'))),
             ("Más de 4,5 tarjetas", pct(g('T_TOT4.5', 'más')))]
    t_html = "".join(f"<div><span>{lab}</span><b>{v}</b></div>" for lab, v in tiles)
    if not bar:   # «Claves en números» de la ficha (opción A de los bocetos del 9/12/2026): anillos y goles esperados en barras
        L = 2 * np.pi * 38
        def anillo(lab, v):
            if v is None or v != v:
                return ""
            return (f"<div class='rng' title='{lab}: {pct(v)}'><svg viewBox='0 0 92 92' aria-hidden='true'><circle cx='46' cy='46' r='38' class='bg'/>"
                    f"<circle cx='46' cy='46' r='38' class='fg' style='--L:{L:.1f};--o:{L * (1 - float(v)):.1f}'/></svg>"
                    f"<b>{100 * float(v):.0f}<small>%</small></b><span>{lab}</span></div>")
        rgs = "".join(anillo(lab, v) for lab, v in (("Más de 2,5 goles", g('TOT2.5', 'más')), ("Ambos marcan", g('BTTS', 'sí')),
                                                     ("Más de 9,5 córners", g('C_TOT9.5', 'más')), ("Más de 4,5 tarjetas", g('T_TOT4.5', 'más'))))
        mx = max(2.0, float(lh), float(la)) * 1.25
        xg = "".join(f"<div class='xg-r'>{crests.img(t, 24)}<b>{e(t)}</b><span class='xg-b'><i style='width:{100 * float(v) / mx:.0f}%;background:{_color_barra(t)}'></i></span>"
                     f"<em>{f'{float(v):.1f}'.replace('.', ',')}</em></div>" for t, v in ((home, lh), (away, la)))
        t_html = f"<div class='rgs'>{rgs}</div><div class='xg'><span class='xg-k'>Goles previstos</span>{xg}</div>"
    sc = " · ".join(f"<span class='nw'><b>{e(x)}</b>\u00a0{pct(v)}</span>" for x, v in scores)   # el % no se queda solo en el móvil
    sc3 = "".join(f"<div><b>{e(x)}</b><span>{pct(v)}</span></div>" for x, v in scores)   # en «Claves», tres casillas (23/12/2026)
    pick = ""
    if top is not None and not _sin_mercados():
        # formato A «Raya ámbar» (elegido el 18/12/2026 entre cuatro: el verde claro «parecía anticuado»)
        pick = (f"<div class='pb-pick'><div class='pb-pt'><span>Lo más seguro del partido</span><b>{e(_sel_text(top.market, top.outcome, home, away))}</b></div>"
                f"<button type='button' class='go-tab pb-go' data-go='apuestas'>Ver las apuestas <i aria-hidden='true'>→</i></button></div>")
    return f"""<div class="pb">{bar1x2(home, away, (h, dr, a), fav=k) if bar else ''}
{f'<div class="pb-tiles">{t_html}</div>' if bar else t_html}
{f'<div class="pb-foot"><span>Marcadores más probables: {sc}</span><span>{e(odds)}</span></div>' if bar else
 f'<div class="pb-foot mk"><span class="xg-k">Marcadores más probables</span><div class="mk3">{sc3}</div>' + (f'<span>{e(odds)}</span>' if odds else '') + '</div>'}{pick}</div>"""


def match_banner(home: str, away: str, center: str, sub: str = "") -> str:
    """Cabecera de la ficha: escudos grandes, nombres y, en medio, la hora o el marcador."""
    from . import crests
    return f"""<div class="mban"><div class="mbt h">{crests.img(home, 72)}<b>{e(home)}</b></div>
<div class="mc">{center}{f'<small>{sub}</small>' if sub else ''}</div>
<div class="mbt a">{crests.img(away, 72)}<b>{e(away)}</b></div></div>"""


def compare_html(home: str, away: str, date, lh=None, la=None, bare: bool = False) -> str:
    """Comparativa visual de los dos equipos (barras enfrentadas)."""
    A, B = season_stats(home, date), season_stats(away, date)
    if not A or not B:
        return ""
    rows = [("Posición", A["pos"], B["pos"], lambda v: f"{v}.º", True), ("Puntos", A["pts"], B["pts"], str, False),
            ("Puntos en los últimos 5", A["f5"], B["f5"], str, False),
            ("Goles a favor por partido", A["gfpg"], B["gfpg"], lambda v: f"{v:.1f}".replace(".", ","), False),
            ("Goles en contra por partido", A["gapg"], B["gapg"], lambda v: f"{v:.1f}".replace(".", ","), True)]
    if lh is not None and la is not None and lh == lh and la == la:
        rows.append(("Goles previstos en este partido", lh, la, lambda v: f"{v:.1f}".replace(".", ","), False))
    out = []
    for lab, a, b, fmt, low in rows:
        if low:   # menos es mejor: la barra mide lo «bueno»
            sa, sb = (1 / max(a, .01)), (1 / max(b, .01))
        else:
            sa, sb = a, b
        tot = (sa + sb) or 1
        wa, wb = 100 * sa / tot, 100 * sb / tot
        out.append(f"<div class='cmp-r'><span class='va{' w' if sa > sb else ''}'>{fmt(a)}</span><span class='bars'><i class='ba' style='width:{wa:.0f}%'></i><i class='bb' style='width:{wb:.0f}%'></i></span>"
                   f"<span class='vb{' w' if sb > sa else ''}'>{fmt(b)}</span><small>{e(lab)}</small></div>")
    if bare:
        return "".join(out)
    return f"<div class='panel cmp'><h3>Cara a cara en datos</h3>{''.join(out)}</div>"


def fx_row(sid: str, hour: str, home: str, away: str, probs, date, score=None, extra: str = "", ko=None) -> str:
    """Fila de partido: local y visitante a la misma altura, forma debajo de cada uno y, en medio, el 1 X 2
    (por jugar) o el marcador con la marca de si salió nuestro signo (jugado)."""
    from . import crests
    if score is not None:
        mid = f"<span class='sc'>{score[0]}<i>-</i>{score[1]}</span>{extra}"
        cls = " done"
    elif probs and all(v == v for v in probs):
        k = int(np.argmax(probs))
        q3 = pct3(probs)     # los tres suman 100 (11/12/2026: 81/12/8)
        # B30 (20/12/2026): si dos signos empatan en lo que se ve (37 % y 37 %), los dos van resaltados y salen en la fila del móvil
        _mx = max(q3)
        mid = "".join(f"<span class='o{' on' if q3[i] == _mx else ''}'><small>{lab}</small>{q3[i]}%</span>" for i, lab in enumerate("1X2"))
        mid = f"<span class='ox'>{mid}</span>"
        cls = ""
    else:
        mid, cls = ("<span class='ox nd vs'>vs</span>" if hour == "Por confirmar" else "<span class='ox nd'>–</span>"), ""
    live = ""   # sin resultado: el navegador pone «En juego» cuando pasa la hora de inicio (RELDATE_JS)
    if score is None and ko is not None and ko is not pd.NaT:
        try:
            live = f' data-ko="{pd.Timestamp(ko).tz_convert("UTC"):%Y-%m-%dT%H:%M:%SZ}"'
        except (TypeError, ValueError):
            live = ""
    if hour == "Por confirmar":   # 14/12/2026: en pequeño y en dos líneas, sin salirse de su casilla
        return (f'<a class="fx pc" href="#{sid}"><span class="tm pc"><small>Hora</small>por confirmar</span>'
                f'<span class="tq h"><span class="nm"><b>{e(nombres.corto(home))}</b>{form_of(home, date)}</span>{crests.img(home, 24)}</span>'
                f'<span class="mid">{mid}</span>'
                f'<span class="tq a">{crests.img(away, 24)}<span class="nm"><b>{e(nombres.corto(away))}</b>{form_of(away, date, "a")}</span></span></a>')
    tm = ('<span class="tm pc" title="Hora por confirmar">Sin hora</span>' if not hour and score is None
          else f'<span class="tm">{e(hour or "–")}{"<em class=\'live\' hidden></em>" if live else ""}</span>')
    return (f'<a class="fx{cls}" href="#{sid}"{live}>{tm}'
            f'<span class="tq h"><span class="nm"><b>{e(nombres.corto(home))}</b>{form_of(home, date)}</span>{crests.img(home, 24)}</span>'
            f'<span class="mid">{mid}</span>'
            f'<span class="tq a">{crests.img(away, 24)}<span class="nm"><b>{e(nombres.corto(away))}</b>{form_of(away, date, 'a')}</span></span></a>')


ARCH_FICHAS: list[str] = []


ONCES_LAZY: dict = {}   # match_id → once dibujado de las fichas cortas (se escribe en onces/<temporada>.json)


def ficha_archivo(r, ko, sid: str, ps: pd.DataFrame, acta: str) -> str:
    """Ficha corta de un partido jugado sin previa en vivo: marcador, vídeo, goles, cifras y onces, y el acta entera."""
    sc = (int(r.fthg), int(r.ftag))
    head = ficha_header(r, _day_label(pd.Timestamp(r.date)) + f", {ko:%H:%M}", score=sc)
    out = []
    vid = video_html(r)   # los goleadores van en la cabecera, con su minuto (10/12/2026: no se repiten aquí)
    mv = mejor_html(r)
    if vid or mv:     # 21/12/2026: sin texto, el vídeo a todo el ancho o, si hay «El mejor del partido», este al lado (antes, la mitad en blanco)
        out.append(_cap("›", "Cómo fue", (f"<div class='vc-dos'><div class='vc-txt'>{mv}</div>{vid}</div>" if vid and mv
                                         else f"<div class='vc-solo'>{vid}</div>" if vid else mv), "ax-hero"))
    rt = _fx.linea_html(r, incidencias(r.match_id), jl)   # la línea del partido (14/12/2026: en vez de la carrera de tiros)
    ms = match_stats_html(r, bare=True)
    # 21/12/2026 (boceto C aprobado): la línea, las cifras y los onces, en un solo bloque «El partido». Pesa unos KB por partido:
    # va en onces/<temporada>.json y llega al abrir la ficha; hasta entonces (o si falla), lo de siempre
    try:
        _blq = _pcm.bloque_partido(_sys.modules[__name__], r) if ps is not None and not ps.empty and (ps.starter == 1).any() else ""
    except Exception as ex:
        print(f"[aviso] el partido en el campo de {r.match_id}: {ex}")
        _blq = ""
    if _blq:
        ONCES_LAZY[r.match_id] = _blq
        _xi = ps[ps.starter == 1]
        _txt = "".join(f"<p class='ar-xi'><b>{e(nm)}:</b> " + ", ".join(jl(n) for n in _xi[_xi.side == sd].player) + "</p>" for sd, nm in (("home", r.home), ("away", r.away)))
        _fb = (rt or "") + (f"<div class='cmp-grid'>{cmp_head(r.home, r.away)}{ms}</div>" if ms else "") + _txt
        out.append(_pcm.seccion(_sys.modules[__name__], f"<div class='lu-lazy' data-m='{e(r.match_id)}'>{_fb}</div>", r.match_id, 1))
        ps = None
        rt = ms = ""
    if rt:
        out.append(_cap(1, "La línea del partido", rt))
    if ms:
        out.append(_cap(1 + bool(rt), "El partido en cifras", f"<div class='cmp-grid'>{cmp_head(r.home, r.away)}{ms}</div>"))
    if ps is not None and not ps.empty and (ps.starter == 1).any():
        xi = ps[ps.starter == 1]
        orden = {"G": 0, "D": 1, "M": 2, "F": 3}
        def once(sd):
            x = xi[xi.side == sd].assign(o=lambda d: d.pos.astype(str).str[:1].map(orden).fillna(2)).sort_values("o")
            return ", ".join(jl(n) for n in x.player)
        texto = f"<p class='ar-xi'><b>{e(r.home)}:</b> {once('home')}</p><p class='ar-xi'><b>{e(r.away)}:</b> {once('away')}</p>"
        # los onces dibujados en el campo, como en las fichas completas (aprobado por el usuario el 11/12/2026). Pesan unos 23 KB
        # cada uno: van en onces/<temporada>.json, que se descarga al abrir la primera ficha corta; hasta entonces, la lista
        try:
            X = played_xi(r.match_id)
            if X[0] and X[0].get("home") and X[0].get("away"):
                ONCES_LAZY[r.match_id] = lineup_card(r.home, r.away, X[0], X[1], X[2], "Once inicial", slug(r.match_id)[2:] + "z", r.match_id)
        except Exception as ex:
            print(f"[aviso] once dibujado de {r.match_id}: {ex}")
        body = (f"<div class='lu-lazy' data-m='{e(r.match_id)}'>{texto}</div>" if r.match_id in ONCES_LAZY else texto)
        out.append(_cap((2 if ms else 1) + bool(rt), "Los onces", body, "ax-lu" if r.match_id in ONCES_LAZY else ""))
    out.append(f"<p class='ar-mas'><a href='#{acta}'>Ver el acta completa →</a></p>")
    return named_html(f"""<section class="detail" id="{sid}" style="{cc_style(r.home, r.away)}" hidden>
  <a class="back" href="#inicio">← Todos los partidos</a>
  {head}
  <div class='ax'>{''.join(out)}</div>
  <a class="back" href="#inicio">← Todos los partidos</a>
</section>""", r.home, r.away)


def fill_played_jornadas(matches: pd.DataFrame) -> int:
    """Completa cada jornada del navegador con TODOS sus partidos jugados: los que no tienen ficha propia
    (sin predicción en vivo guardada) abren la ficha del archivo, que trae resultado, pronóstico y vídeo."""
    import urllib.parse
    from .recap import kickoff_utc
    if not JD:
        return 0
    cur = matches[matches.played].season.max()
    have = {x["info"]["mid"] for J in JD.values() for x in J["up"] + J["done"] if x.get("info")}
    have |= {x.get("mid") for J in JD.values() for x in J["done"] if x.get("mid")}
    md = pd.to_numeric(matches.matchday, errors="coerce")
    m = matches[(matches.season == cur) & matches.played & md.notna() & ~matches.match_id.isin(have)].copy()
    if m.empty:
        return 0
    for j in sorted(set(pd.to_numeric(m.matchday).astype(int))):   # la temporada entera, desde la jornada 1
        JD.setdefault(j, {"up": [], "done": [], "prev": []})
    m["ko"] = kickoff_utc(m).to_numpy()
    ko = pd.to_datetime(m.ko, utc=True).dt.tz_convert("Europe/Madrid")
    # lo que dimos antes del partido: la predicción en vivo emitida antes del inicio o, si no la hubo, la simulada
    ids = ",".join("'" + x.replace("'", "''") + "'" for x in m.match_id)
    q = db.query(f"SELECT match_id, outcome, value, kind, created_at FROM predictions WHERE model='blend' AND market='1X2' AND match_id IN ({ids})")
    P = {}
    if not q.empty:
        kmap = dict(zip(m.match_id, pd.to_datetime(m.ko, utc=True)))
        q["t"] = pd.to_datetime(q.created_at, utc=True, errors="coerce")
        q = q[(q.kind != "live") | (q.t < q.match_id.map(kmap))]
        q["rk"] = (q.kind == "live").astype(int)
        q = q.sort_values(["rk", "created_at"]).groupby(["match_id", "outcome"]).tail(1)
        for mid, g in q.groupby("match_id"):
            d = dict(zip(g.outcome.astype(str), g.value))
            v = (d.get("H", d.get("1")), d.get("D", d.get("X")), d.get("A", d.get("2")))
            if all(x is not None for x in v):
                t = sum(v)
                P[mid] = tuple(x / t for x in v)
    try:
        ps = db.query(f"SELECT match_id, side, player_id, player, pos, starter, totalGoals FROM player_stats WHERE match_id IN ({ids})")
    except Exception:
        ps = pd.DataFrame()
    ARCH_FICHAS.clear()
    ONCES_LAZY.clear()
    for r, k in zip(m.itertuples(), ko):
        sid = slug(r.match_id) + "-final"
        sc = (int(r.fthg), int(r.ftag))
        try:
            ARCH_FICHAS.append(ficha_archivo(r, k, sid, ps[ps.match_id == r.match_id] if not ps.empty else ps,
                                             "a/" + urllib.parse.quote(r.match_id)))
        except Exception as ex:
            print(f"[aviso] ficha de archivo {r.match_id}: {ex}")
            sid = "a/" + urllib.parse.quote(r.match_id)
        JD[int(r.matchday)]["done"].append({"ko": k, "mid": r.match_id,
                                            "info": {"home": r.home, "away": r.away, "p": P.get(r.match_id), "mid": r.match_id,
                                                     "sid": sid, "ko": k, "score": sc},
                                            "html": fx_row(sid, f"{k:%H:%M}", r.home, r.away, None, r.date, score=sc)})
    return len(m)


FUT_FICHAS: list[str] = []
_GOLEADOR: dict = {}


def _goleador(team: str):
    """Máximo goleador del equipo en Liga esta temporada: (nombre, goles) o None."""
    if not _GOLEADOR:
        try:
            m = MATCHES_REF.get("m")
            cur = m[m.played].season.max()
            ps = nombres.un_nombre(db.query("SELECT team, player, player_id, match_id, totalGoals FROM player_stats WHERE match_id LIKE ?", (f"{cur}_%",)))
            g = ps.groupby(["team", "player"]).totalGoals.sum().reset_index().sort_values(["team", "totalGoals"], ascending=[True, False])
            from . import fichajes as _fc
            for t, x in g.groupby("team"):
                x = x[~x.player.isin(_fc.se_fue(t))]      # el que se ha ido ya no es su goleador
                if x.empty:
                    continue
                top = x.iloc[0]
                _GOLEADOR[t] = (str(top.player), int(top.totalGoals)) if top.totalGoals > 0 else None
        except Exception:
            _GOLEADOR["_"] = None
    return _GOLEADOR.get(team)


def fut_body(r, matches: pd.DataFrame) -> str:
    """Lo que ya sabemos de un partido lejano, sin previa (pedido por el usuario el 14/12/2026: «que la ficha tuviese algunos
    datos que al menos tenemos ya»): cómo llegan con cifras de la tabla, el cara a cara, la ida y las bajas largas."""
    from . import bajas as _bj
    from . import crests
    hoy = pd.Timestamp.today().normalize()
    T = _tablas(hoy)
    H, A = r.home, r.away
    out = []
    if T:
        g = {t: _pos(T, "general", t) for t in (H, A)}
        v = {H: _pos(T, "casa", H), A: _pos(T, "fuera", A)}
        if g[H] and g[A]:
            rec = lambda x: f"{x['g']}-{x['e']}-{x['p']}" if x and x["pj"] else "–"
            filas = [("Puesto", f"{g[H]['pos']}.º", f"{g[A]['pos']}.º", -g[H]["pos"], -g[A]["pos"]),
                     ("Puntos", str(g[H]["pts"]), str(g[A]["pts"]), g[H]["pts"], g[A]["pts"]),
                     ("Ganados · empatados · perdidos", rec(g[H]), rec(g[A]), None, None),
                     ("Goles a favor", str(g[H]["gf"]), str(g[A]["gf"]), g[H]["gf"], g[A]["gf"]),
                     ("Goles en contra", str(g[H]["gc"]), str(g[A]["gc"]), -g[H]["gc"], -g[A]["gc"])]
            if v[H] and v[A] and v[H]["pj"] and v[A]["pj"]:
                filas.append(("Él en casa · él fuera", f"{v[H]['pts']} pts <small>({rec(v[H])})</small>", f"{v[A]['pts']} pts <small>({rec(v[A])})</small>",
                              v[H]["pts"] / v[H]["pj"], v[A]["pts"] / v[A]["pj"]))
            gh, ga = _goleador(H), _goleador(A)
            if gh or ga:
                gl = lambda x: f"{jl(x[0])} <small>{x[1]}</small>" if x else "–"
                filas.append(("Máximo goleador", gl(gh), gl(ga), None, None))
            rows = "".join(f"<div class='fl-r'><span class='l{' gana' if a_ is not None and a_ > b_ else ''}'>{x}</span><small>{e(lab)}</small>"
                           f"<span class='r{' gana' if b_ is not None and b_ > a_ else ''}'>{y}</span></div>" for lab, x, y, a_, b_ in filas)
            out.append(f"<div class='panel fut-ll'><h3>Cómo llegan</h3><div class='fl-h'>{_eq_lk(H, crests.img(H, 30) + e(nombres.corto(H)))}"
                       f"{_eq_lk(A, e(nombres.corto(A)) + crests.img(A, 30))}</div>{rows}</div>")
    pl = matches[matches.played & (matches.date < r.date)]
    der = []
    try:
        der.append(h2h_html(pl, r, cron=False))
    except Exception:
        pass
    cur = matches[matches.played].season.max()
    ida = matches[matches.played & (matches.season == cur) & (matches.home == A) & (matches.away == H)]
    if len(ida):
        x = ida.iloc[-1]
        import urllib.parse as _up
        jn = pd.to_numeric(x.matchday, errors="coerce")
        pie = (f"Jornada {int(jn)} · " if pd.notna(jn) else "") + f"{x.date.day} de {MESES_L[x.date.month - 1]}"
        der.append(f"<div class='panel fut-ida'><h3>La ida</h3><a class='fid' href='#{slug(x.match_id)}-final'>"
                   f"<span class='fid-e'>{crests.img(x.home, 34)}<b>{e(nombres.corto(x.home))}</b></span>"
                   f"<span class='fid-m'>{int(x.fthg)}<i></i>{int(x.ftag)}</span>"
                   f"<span class='fid-e fid-v'><b>{e(nombres.corto(x.away))}</b>{crests.img(x.away, 34)}</span>"
                   f"<span class='fid-p'>{pie} · <u>Ver el partido →</u></span></a></div>")
    try:
        from . import fichajes as _fc
        bj = _fc.sin_idos([b for b in _bj.load() if b.get("equipo") in (H, A) and b.get("hasta") and _bj.sigue(b, r.date)], r.date)
    except Exception:
        bj = []
    if bj:
        der.append(f"<div class='panel fut-bj'><h3>Bajas largas</h3>{bajas_equipos(bj, [H, A], vacio=False)}"
                   f"<p class='note'>Solo las que ya tienen fecha de vuelta posterior al partido.</p></div>")
    nota = "<p class='fut-n'>El pronóstico, la previa y las bajas de última hora salen la semana del partido.</p>"
    return f"{nota}<div class='fut-g'><div>{''.join(out)}</div><div>{''.join(der)}</div></div>"


def fill_future_jornadas(matches: pd.DataFrame) -> int:
    """Jornadas por venir, todo el calendario: cada partido con una ficha ligera (equipos, fecha y estadio). Van aparte
    («fut») para no mover la jornada en curso; la previa y el pronóstico llegan la semana del partido."""
    from .recap import kickoff_utc
    FUT_FICHAS.clear()
    cur = matches[matches.played].season.max()
    have = {x["info"]["mid"] for J in JD.values() for x in J["up"] + J["done"] if x.get("info")}
    md = pd.to_numeric(matches.matchday, errors="coerce")
    m = matches[(matches.season == cur) & ~matches.played.astype(bool) & md.notna() & ~matches.match_id.isin(have)].copy()
    if m.empty:
        return 0
    m["ko"] = kickoff_utc(m).to_numpy()
    ko = pd.to_datetime(m.ko, utc=True).dt.tz_convert("Europe/Madrid")
    now = pd.Timestamp.now(tz="Europe/Madrid")
    n = 0
    for r, k in zip(m.itertuples(), ko):
        if pd.isna(k) or k < now - pd.Timedelta(days=1):
            continue
        sid = slug(r.match_id) + "-prox"
        conf = isinstance(r.time, str) and bool(r.time.strip())   # sin hora en el calendario: por confirmar
        if not conf:
            k = pd.Timestamp(r.date).tz_localize("Europe/Madrid") if pd.Timestamp(r.date).tzinfo is None else pd.Timestamp(r.date)
        hora = f"{k:%H:%M}" if conf else "—"
        J = JD.setdefault(int(r.matchday), {"up": [], "done": [], "prev": []})
        hora_fila = hora if conf else "Por confirmar"   # 13/12/2026: en la lista, no una raya suelta
        J.setdefault("fut", []).append({"ko": k, "mid": r.match_id, "pc": not conf,
                                       "info": {"home": r.home, "away": r.away, "p": None, "mid": r.match_id, "sid": sid,
                                                "ko": k, "score": None},
                                       "html": fx_row(sid, hora_fila, r.home, r.away, None, r.date)})
        head = ficha_header(r, _day_label(k) if conf else f"Jornada del {_day_label(k).split(' ', 1)[-1]}", hora=hora if conf else "", ko=k,
                            before=min(pd.Timestamp(r.date), pd.Timestamp.today().normalize()))
        FUT_FICHAS.append(named_html(f"""<section class="detail" id="{sid}" style="{cc_style(r.home, r.away)}" hidden>
  <a class="back" href="#inicio">← Todos los partidos</a>
  {head}
  {fut_body(r, matches)}
  <a class="back" href="#inicio">← Todos los partidos</a>
</section>""", r.home, r.away))
        n += 1
    return n


# ---------------------------------------------------------------------------- la recomendación de cada partido
# Como mucho dos por partido (ver recap.REC_TIPOS): «la recomendada», una simple de mercado principal con cuota
# 1,50-1,80, y «con más cuota», la combinada conservadora del partido (2,00-2,50). Lo demás son estimaciones.


# 17/12/2026 (aprobado: «sí a todo»): Segunda lleva también las apuestas por partido de Primera (lo más seguro, otras opciones,
# combinadas del partido, jugadores y «Todos los mercados» con las estadísticas previstas de córners, tarjetas y tiros). Las de
# varios partidos y las simples con valor siguen solo en Primera: en Segunda no hay cuotas reales.
MERCADOS_SEGUNDA = True


def _sin_mercados() -> bool:
    return config.SEGUNDA and not MERCADOS_SEGUNDA


def recomendadas(mid: str, res: dict | None = None) -> list[dict]:
    from . import picks as _pk
    res = res or RES_REF.get("res") or {}
    out = []
    rec = res.get("rec")
    if rec is None and res.get("catalog") is not None:
        rec = res["rec"] = _pk.recomendada(res["catalog"])
    if rec is not None and not rec.empty:
        s = rec[rec.match_id == mid]
        if len(s):
            x = s.iloc[0]
            out.append({"tipo": "La recomendada", "legs": [x.to_dict()], "prob": float(x.prob), "odds": float(x.odds),
                        "fair": float(x.fair), "real": x.odds_src == "real"})
    sg = [x for x in (res.get("sgp") or {}).get(mid) or [] if x.get("perfil", "Conservadora") == "Conservadora"]
    if sg:
        c = sg[0]
        out.append({"tipo": "Con más cuota", "legs": c["legs"], "prob": float(c["prob"]), "odds": float(c["odds"]),
                    "fair": float(c["fair"]), "real": False})
    return out


es_recomendada = recap.es_recomendada
REC_NOTA = ("En cada partido, <b>la recomendada</b>: una apuesta sencilla de resultado, goles o hándicap que se paga entre 1,50 y 1,80. "
            "Y, si la hay, <b>una con más cuota</b>: dos o más apuestas del mismo partido juntas que se pagan entre 2,00 y 2,50.")
_LV: dict = {}


def _live_picks(matches: pd.DataFrame) -> pd.DataFrame:
    """Apuestas publicadas antes del inicio (última versión), leídas una vez por compilación."""
    if _LV.get("k") != id(matches):
        _LV["k"], _LV["p"] = id(matches), recap.valid_live_picks(matches)
    return _LV["p"]


def _leg_result(l: dict, info: pd.DataFrame, settled: dict):
    """Resultado de una selección ya jugada: win / lose / void (None si su partido no se ha jugado)."""
    from .learning import settle_match
    m_ = l["match_id"]
    if m_ not in settled:
        row = info.loc[m_] if m_ in info.index else None
        settled[m_] = settle_match(row) if row is not None and bool(row.played) else {}
    return settled[m_].get((l["market"], l["outcome"]))


def recomendacion_jugada_html(mid: str, home: str, away: str, matches: pd.DataFrame) -> str:
    """Las (como mucho dos) recomendaciones publicadas antes del partido, cada una con su resultado."""
    import json as _json
    lv = _live_picks(matches)
    if lv is None or lv.empty:
        return ""
    p = lv[es_recomendada(lv, recap.REC_DESDE) & (lv.match_id == mid)]
    if p.empty:
        return ""
    info, settled, rows = matches.set_index("match_id"), {}, ""
    for t in recap.REC_TIPOS:
        for x in p[p.ptype == t].itertuples():
            legs = _json.loads(x.legs)
            sel = []
            for l in legs:
                r_ = _leg_result(l, info, settled)
                ic, cl = {"win": ("✓", "res-win"), "lose": ("✗", "res-lose"), "void": ("↺", "nd")}.get(r_, ("·", "nd"))
                mark = f"<span class='{cl}'>{ic}</span> " if len(legs) > 1 else ""
                sel.append(f"<span>{mark}{e(_sel_text(l['market'], l['outcome'], home, away))}</span>")
            res = x.result if isinstance(x.result, str) else None
            if res is None:      # 20/12/2026 (F1): sin resultado guardado, sale de sus selecciones ya liquidadas
                rs = [_leg_result(l, info, settled) for l in legs]
                if rs and all(v is not None for v in rs):
                    res = ("lose" if "lose" in rs else "win" if "win" in rs else "void")
            badge = {"win": "<span class='chip ok'>Acertada</span>", "lose": "<span class='chip warn'>Fallada</span>",
                     "void": "<span class='chip'>Devuelta</span>"}.get(res, "<span class='chip'>Sin resolver</span>")
            real = all(l.get("odds_src") == "real" for l in legs) and len(legs) == 1
            rows += (f"<div class='rc-r {'p' if t == 'recomendada' else 'a'}'><span class='rc-t'>{e(recap.REC_NOMBRE[t])}</span>"
                     f"<b>{'<i>+</i>'.join(sel)}</b><span class='rc-res'>{badge}</span>"
                     f"<span class='rc-o'>cuota {'' if real else 'estimada '}<b>{_c(x.odds)}</b></span></div>")
    return f"<div class='rc-card rc-done'>{rows}</div>" if rows else ""


def billete_html(mid: str, home: str, away: str, when: str, res: dict | None = None, ir: str = "", cls: str = "", attrs: str = "",
                 cabecera: bool = True) -> str:
    """El «billete» de Apuestas: equipos en azul marino y la recomendada en grande con su cuota en ámbar. Va en la página
    de Apuestas y, desde el 18/12/2026 (x1, aprobado), también en la pestaña Apuestas de la ficha del partido."""
    from . import crests
    rec = (recomendacion_html(mid, home, away, "", res)
           or "<p class='note'>En este partido ninguna apuesta llega al listón de la recomendada.</p>")
    go = f"<a class='apm-go' href='#{ir}'>Ver el partido →</a>" if ir else ""
    # 20/12/2026 (C9): dentro de la ficha del partido la franja azul con los equipos y la fecha repite la cabecera: sale sin ella
    cab = (f"<div class='apm-h'>{crests.img(home, 44)}<div class='apm-t'><b>{nombres.doble(home)} – {nombres.doble(away)}</b>"
           f"<small>{e(when)}</small></div>{crests.img(away, 44)}{go}</div>") if cabecera else ""
    return f"<div class='apm{cls}'{attrs}>{cab}{rec}"


def recomendacion_html(mid: str, home: str, away: str, href: str = "", res: dict | None = None) -> str:
    recs = recomendadas(mid, res)
    if not recs:
        return ""
    rows = ""
    for r in recs:
        # cada «+» va dentro de la selección que le sigue, para que no se parta ni quede suelto al principio o al final de línea
        sel = "".join(f"<span{'' if i == 0 else ' class=\'rc-u\''}>{'' if i == 0 else '<i>+</i>'}{e(_sel_text(l['market'], l['outcome'], home, away))}</span>"
                      for i, l in enumerate(r["legs"]))
        why = _porque_rec(r, home, away, res, as_html=True)
        rows += (f"<div class='rc-r {'p' if r['tipo'] == 'La recomendada' else 'a'}'><span class='rc-t'>{e(r['tipo'])}</span>"
                 f"<b>{sel}</b><span class='rc-p'>{nivel_p(r['prob'])}</span>"
                 f"<span class='rc-o'>cuota {'' if r.get('real') else 'estimada '}<b>{_c(r['odds'])}</b></span>"
                 + (f"<details class='rc-mi'><summary>Más info</summary><div class='rc-mx'>{why}</div></details>" if why else "") + "</div>")
    head = (f"<a class='rc-h' href='{href}'>{e(home)} – {e(away)} <span>→</span></a>" if href else "")
    return f"<div class='rc-card'>{head}{rows}</div>"


def recomendacion_resumen_html(mid: str, home: str, away: str, res: dict | None = None) -> str:
    """«Nuestra recomendación» del Resumen de un partido por jugar (21/12/2026, aprobado): la misma pieza que la de la ficha jugada
    (`.rc-card.rc-done`: «La recomendada» y «Con más cuota», con el «+» ámbar entre las selecciones de la combinada), pero donde la
    jugada pone «Acertada/Fallada» va la cuota estimada, en etiqueta ámbar (la recomendada) o azul marino (la de más cuota), como en
    el billete de Apuestas. Vacío si el partido no tiene recomendación."""
    rows = ""
    for r in recomendadas(mid, res):
        sel = "".join(f"<span{'' if i == 0 else ' class=\'rc-u\''}>{'' if i == 0 else '<i>+</i>'}{e(_sel_text(l['market'], l['outcome'], home, away))}</span>"
                      for i, l in enumerate(r["legs"]))   # cada «+» va dentro de la selección que le sigue: no se queda suelto en el móvil
        rows += (f"<div class='rc-r {'p' if r['tipo'] == 'La recomendada' else 'a'}'><span class='rc-t'>{e(r['tipo'])}</span><b>{sel}</b>"
                 f"<span class='rc-res'><span class='rc-cu'>Cuota{'' if r.get('real') else ' estimada'}<b>{_c(r['odds'])}</b></span></span></div>")
    return f"<div class='rc-card rc-done'>{rows}</div>" if rows else ""


def apuestas_html(res: dict) -> str:
    """Apuestas por jornada, solo con partidos por jugar: la apuesta de la jornada y, arriba, todos los partidos para
    elegir uno; de cada partido, su recomendación y lo más seguro. Debajo, las combinadas de varios y las simples con valor."""
    from . import crests
    t = res["target"].copy()
    M_ = MATCHES_REF.get("m")
    pasadas = _apuestas_pasadas(M_)      # 21/12/2026: jornadas jugadas con recomendada guardada antes del inicio
    if t.empty and not pasadas:
        return "<p class='note'>No hay partidos pendientes.</p>"
    t["md"] = pd.to_numeric(t.matchday, errors="coerce") if len(t) else pd.Series(dtype=float)
    if M_ is not None:   # la jornada de hoy manda sobre la que tenía la predicción guardada (en Segunda se reestima al ingerir)
        t["md"] = t.match_id.map(dict(zip(M_.match_id, pd.to_numeric(M_.matchday, errors="coerce")))).fillna(t.md)
    pend = set(t.match_id)
    info = t.set_index("match_id") if len(t) else t
    safe = res["safe"]
    ko, sin_h = {}, set()     # `sin_h`: sin hora confirmada (el `ko` de la fila sirve para ordenar, no para enseñarlo)
    for J_ in JD.values():
        for x in J_.get("up", []) + J_.get("done", []):
            i_ = x.get("info") or {}
            if i_.get("mid") and x.get("ko") is not None:
                ko[i_["mid"]] = pd.Timestamp(x["ko"])
                k_ = pd.Timestamp(i_["ko"]) if i_.get("ko") is not None else ko[i_["mid"]]
                if not (k_.hour or k_.minute):
                    sin_h.add(i_["mid"])
    try:
        cur = jornada_actual()
    except Exception:
        cur = None
    mds = sorted(int(x) for x in t.md.dropna().unique()) if len(t) else []
    if cur is not None:   # la jornada en curso primero; las anteriores (partidos aplazados) al final
        mds = [m for m in mds if m >= cur] + [m for m in mds if m < cur]
    blocks, opts = [], ""
    jug_pk = None
    if pasadas:
        try:
            jug_pk = _picks_jugadas(M_)
        except Exception as ex:
            print(f"[aviso] apuestas de lo jugado de la jornada: {ex}")
    opt_de = {}   # jornada -> <option>; salen en orden de jornada, y se abre la de hoy
    # si a la jornada en curso le queda un partido, debajo va ya la siguiente (aprobado el 14/12/2026)
    junta = len(mds) > 1 and cur is not None and mds[0] == cur and mds[1] > mds[0] and int((t.md == mds[0]).sum()) == 1
    _vis = lambda i: "" if i == 0 or (junta and i == 1) else " hidden"
    _tit = lambda i, m, nj=0: (f"Queda de la jornada {m}" if junta and i == 0 and not nj else f"Jornada {m} · elige un partido" if junta and i <= 1
                               else "Elige un partido")
    _cif_pend = lambda n, m: f"{'partido por jugar' if n == 1 else 'partidos por jugar'} en la jornada {m}"   # la cifra de la cabecera cambia con la jornada elegida
    for i, m in enumerate(mds):
        tm = t[t.md == m].copy()
        tm["k"] = tm.match_id.map(ko)
        tm = tm.sort_values(["k", "date", "time"], na_position="last")
        ids = set(tm.match_id)
        aplazado = cur is not None and m < cur
        opt_de[m] = f"<option value='a{m}'{' selected' if i == 0 else ''}>Jornada {m}{' · aplazado' if aplazado else ''}</option>"
        chips, panels = "", ""
        # 21/12/2026: los partidos ya jugados de una jornada en curso salen también (casilla con el marcador y la recomendada con su
        # cuota; el resultado, dentro del billete), mezclados con los que faltan por orden de hora
        items = [(r, None) for r in tm.itertuples()]
        if jug_pk is not None:
            for r in pasadas.get(m, []):
                rec_ = recomendacion_jugada_html(r.match_id, r.home, r.away, M_)
                if rec_:
                    items.append((r, rec_))
        items.sort(key=lambda it: (ko.get(it[0].match_id) if ko.get(it[0].match_id) is not None else pd.Timestamp(it[0].date).tz_localize("Europe/Madrid")))
        on_i = next((j for j, it in enumerate(items) if it[1] is None), 0)    # se abre el primero que falta por jugar
        n_jug = sum(1 for it in items if it[1] is not None)
        for k, (r, rec_j) in enumerate(items):
            on = k == on_i
            if rec_j is not None:
                c_, p_ = _apuesta_jugada_pieza(r, rec_j, ko, M_, jug_pk, on)
                chips += c_; panels += p_
                continue
            sid_ = slug(r.match_id)
            kk = ko.get(r.match_id)
            hay_h = kk is not None and r.match_id not in sin_h and (kk.hour or kk.minute)
            dia_ = fdate(kk if kk is not None else r.date)
            when = f"{dia_} · {kk:%H:%M}" if hay_h else f"{dia_} · Sin hora"      # en la casilla; en el billete, entero
            recs = recomendadas(r.match_id, res)
            # 21/12/2026 (P7): en la casilla, bajo los equipos, la recomendada del partido y su cuota, con el vocabulario de las casas;
            # sin recomendada, la casilla queda como antes
            _r0 = next((x for x in recs if x["tipo"] == "La recomendada" and len(x["legs"]) == 1), None)
            _rc = (f"<span class='apk-r'><b>{e(_sel_text(_r0['legs'][0]['market'], _r0['legs'][0]['outcome'], r.home, r.away))}</b>"
                   f"<em>{_c(_r0['odds'])}</em></span>") if _r0 else ""
            chips += (f"<button type='button' class='apk' data-m='{sid_}' aria-pressed='{'true' if on else 'false'}'>"
                      f"<span class='apk-c'>{crests.img(r.home, 34)}<u></u>{crests.img(r.away, 34)}</span>"
                      f"<span class='apk-n'>{e(nombres.corto(r.home))}<br>{e(nombres.corto(r.away))}</span>{_rc}<small>{e(when)}</small></button>")
            usadas = {(l["market"], l["outcome"]) for x in recs for l in x["legs"]}
            sf = safe[(safe.match_id == r.match_id)] if safe is not None and not safe.empty else pd.DataFrame()
            sf = sf[[(a_, b_) not in usadas for a_, b_ in zip(sf.market, sf.outcome)]].sort_values("prob", ascending=False).head(5) if len(sf) else sf
            seg = "".join(f"<li><b>{e(_sel_text(x.market, x.outcome, r.home, r.away))}</b><span>{nivel_p(x.prob)}</span>"
                          f"<em><i>cuota estimada </i>{_c(x.odds)}</em></li>" for x in sf.itertuples())
            panels += (billete_html(r.match_id, r.home, r.away, when.replace("· Sin hora", "· Hora por confirmar"), res, ir=sid_, attrs=f" data-m='{sid_}'{'' if on else ' hidden'}")
                       + (f"<div class='apm-s'><h3>Lo más seguro de este partido</h3><ul>{seg}</ul></div>" if seg and not _sin_mercados() else "")
                       + "</div>")
        # combinadas cuyas selecciones son todas de esta jornada y están por jugar
        cbs = [cb for cb in res.get("combos", []) if cb["legs"] and all(l["match_id"] in ids and l["match_id"] in pend for l in cb["legs"])]
        cb_html = ""
        for cb in cbs:
            legs = "".join(f"<li><b>{e(_sel_text(l['market'], l['outcome'], info.loc[l['match_id']].home, info.loc[l['match_id']].away))}</b><span>{e(info.loc[l['match_id']].home)} – {e(info.loc[l['match_id']].away)}</span>"
                           f"<em>{nivel_p(l['prob'])}</em></li>" for l in cb["legs"])
            cb_html += (f"<div class='ab-c'><div class='ab-ch'><span>{e(cb.get('perfil', ''))}</span><b><small>cuota </small>{_c(cb['odds'])}</b><em>{nivel_p(cb['prob'])}</em></div>"
                        f"<ul>{legs}</ul></div>")
        # sin combinadas: o ya se han jugado casi todos sus partidos, o la jornada es de más adelante y aún no se han hecho
        toca = any(l["match_id"] in ids for cb in res.get("combos", []) for l in cb["legs"])
        n_pend = sum(1 for x in ids if x in pend)
        cb_vacio = ("Esta jornada no quedan combinadas: hay pocos partidos por jugar." if n_pend < 3 or toca
                    else "Las combinadas de esta jornada salen en la semana de sus partidos.")
        v = res["values"]
        v = v[v.match_id.isin(ids)] if not v.empty else v
        v_html = "".join(f"<tr><td class='l'>{e(info.loc[r.match_id].home)} – {e(info.loc[r.match_id].away)}</td><td class='l'>{e(_lab_v(r, info.loc[r.match_id]))}</td>"
                         f"<td>{_c(r.odds)}</td></tr>" for r in v.sort_values("ev", ascending=False).itertuples()) if not v.empty else ""
        J = JD.get(m, {})
        if config.SEGUNDA:   # en Segunda solo las dos recomendaciones de cada partido (sin cuotas reales no hay «con valor»)
            blocks.append(f"""<div class="ad" data-ad="a{m}"{_vis(i)} data-n="{len(tm)}" data-cif="{_cif_pend(len(tm), m)}">
{pick_of_day(J.get('prev', [])) if J.get('prev') and not (junta and i == 0) and len(tm) > 1 else ''}
<section><div class="sub-h"><h2>{_tit(i, m, n_jug)}</h2></div>
{_apks(chips)}
{panels}
</section>
</div>""")
            continue
        # B10 (20/12/2026): sin combinadas ni simples con valor no sale el desplegable (antes se abría para decir que no había nada)
        _mas_ap = ('<details class="ap-more"><summary>Otras apuestas de la jornada</summary>\n' + f"""<section><div class="sub-h"><h2>Combinadas de varios partidos</h2></div>{('<div class="ab-cs">' + cb_html + '</div>') if cb_html else f"<p class='note'>{cb_vacio}</p>"}</section>
<section><div class="sub-h"><h2>Simples con valor</h2></div>{('<div class="tbl-wrap"><table><thead><tr><th class="l">Partido</th><th class="l">Apuesta</th><th>Cuota</th></tr></thead><tbody>' + v_html + '</tbody></table></div>') if v_html else "<p class='note'>Esta jornada ninguna se paga mejor de lo que debería.</p>"}</section>
""" + "</details>") if (cb_html or v_html) else ""
        blocks.append(f"""<div class="ad" data-ad="a{m}"{_vis(i)} data-n="{len(tm)}" data-cif="{_cif_pend(len(tm), m)}">
{pick_of_day(J.get('prev', [])) if J.get('prev') and not (junta and i == 0) and len(tm) > 1 else ''}
<section><div class="sub-h"><h2>{_tit(i, m, n_jug)}</h2></div>
{_apks(chips)}
{panels}
</section>
{_mas_ap}
</div>""")
    # jornadas jugadas con recomendada guardada: casillas con el marcador final y, al abrir el billete, las recomendadas con su resultado
    for mj in sorted(pasadas):
        if mj in opt_de:
            continue
        ultima = not mds and mj == max(pasadas)      # sin partidos por jugar (fin de temporada) se abre la última jugada
        opt_de[mj] = f"<option value='a{mj}'{' selected' if ultima else ''}>Jornada {mj}</option>"
        blocks.append(_apuestas_jugada_html(mj, pasadas[mj], ko, M_, visible=ultima))
    opts = "".join(opt_de[k] for k in sorted(opt_de))
    # el mismo selector que la cabecera de Jornada (‹ JORNADA N ▾ ›); sale en la franja de arriba (`<!--ABLOCKS-->` lo separa)
    nav = (f"<div class='jnav-w'><div class='jnav' role='group' aria-label='Elegir jornada'><button type='button' data-ad-d='-1' aria-label='Jornada anterior'>‹</button>"
           f"<select id='asel' aria-label='Jornada'>{opts}</select><button type='button' data-ad-d='1' aria-label='Jornada siguiente'>›</button></div></div>")
    # B8 (20/12/2026): con una sola jornada no hay selector; B12: las dos notas propias, en una
    return ((nav if len(opt_de) > 1 else "") + "<!--ABLOCKS-->" + "".join(blocks)
            + f"""<p class="note">{REC_NOTA} En las jornadas por jugar solo salen los partidos por jugar; en las jugadas, lo que se recomendó antes de cada partido y cómo salió. La cuota es una estimación: la de tu casa de apuestas puede ser algo distinta.</p>""")


def _apuestas_pasadas(M_) -> dict:
    """Jornadas jugadas de la temporada con al menos una recomendada guardada antes del inicio (`futbol/semana.py`: `valid_live_picks`,
    `es_recomendada(REC_DESDE)`, `pre_kickoff`, la última por partido y tipo). {jornada: [fila del partido, ...]}, con todos los partidos
    jugados de la jornada (los que no tuvieron recomendada también, sin apuesta). Los pendientes de la jornada no salen aquí."""
    if M_ is None:
        return {}
    try:
        lv = _live_picks(M_)
        if lv is None or lv.empty:
            return {}
        p = lv[es_recomendada(lv, recap.REC_DESDE)]
        p = recap.pre_kickoff(p, M_) if len(p) else p
        if p.empty:
            return {}
        season = M_[M_.played].season.max()
        ms = M_[M_.season == season].copy()
        ms["_md"] = pd.to_numeric(ms.matchday, errors="coerce")
        con = set(p.match_id)
        out = {}
        for md, g in ms[ms.played.astype(bool)].groupby("_md"):
            if g.match_id.isin(con).any():
                out[int(md)] = list(g.itertuples())
        return out
    except Exception as ex:
        print(f"[aviso] apuestas de jornadas jugadas: {ex}")
        return {}


def _apks(chips: str) -> str:
    """La rejilla de partidos de Apuestas. De 8 a 14 partidos, en dos filas parejas (cinco columnas con 10, seis con 11 o 12)."""
    n = chips.count("<button type='button' class='apk")
    cols = f' style="--nc:{(n + 1) // 2}"' if 8 <= n <= 14 else ""
    return f'<div class="apks"{cols} role="group" aria-label="Partidos de la jornada">{chips}</div>'


def _picks_jugadas(M_):
    """Las recomendadas guardadas antes del inicio de cada partido (la última por partido y tipo), como en `_apuestas_pasadas`."""
    lv = _live_picks(M_)
    pk = lv[es_recomendada(lv, recap.REC_DESDE)]
    pk = recap.pre_kickoff(pk, M_) if len(pk) else pk
    return pk.sort_values("created_at").drop_duplicates(["match_id", "ptype"], keep="last") if len(pk) else pk


def _apuesta_jugada_pieza(r, rec: str, ko: dict, M_, pk, on: bool) -> tuple[str, str]:
    """(casilla, billete) de un partido jugado en Apuestas: escudos con el marcador final y la recomendada con su cuota
    (sin etiqueta de acertada o fallada); el billete lleva el resultado (la pieza de «Nuestra recomendación» de la ficha jugada)."""
    import json as _json
    from . import crests
    sid_ = slug(r.match_id)
    kk = ko.get(r.match_id)
    when = (f"{fdate(kk)} · {kk:%H:%M}" if kk is not None and (kk.hour or kk.minute) else fdate(kk if kk is not None else r.date))
    marc = f"{int(r.fthg)}<i>-</i>{int(r.ftag)}"
    x0 = pk[(pk.match_id == r.match_id) & (pk.ptype == "recomendada")] if len(pk) else pk
    _rc = ""
    if len(x0):
        x = x0.iloc[-1]
        legs = _json.loads(x.legs)
        if len(legs) == 1:
            _rc = (f"<span class='apk-r'><b>{e(_sel_text(legs[0]['market'], legs[0]['outcome'], r.home, r.away))}</b>"
                   f"<em>{_c(x.odds)}</em></span>")
    chip = (f"<button type='button' class='apk apk-j' data-m='{sid_}' aria-pressed='{'true' if on else 'false'}'>"
            f"<span class='apk-c'>{crests.img(r.home, 34)}<b class='apk-s'>{marc}</b>{crests.img(r.away, 34)}</span>"
            f"<span class='apk-n'>{e(nombres.corto(r.home))}<br>{e(nombres.corto(r.away))}</span>{_rc}<small>{e(when)}</small></button>")
    panel = (f"<div class='apm apm-jug' data-m='{sid_}'{'' if on else ' hidden'}>"
             f"<div class='apm-h'>{crests.img(r.home, 44)}<div class='apm-t'><b>{nombres.doble(r.home)} <span class='apm-sc'>{marc}</span> {nombres.doble(r.away)}</b>"
             f"<small>{e(when)} · final</small></div>{crests.img(r.away, 44)}<a class='apm-go' href='#{sid_}-final'>Ver el partido →</a></div>{rec}</div>")
    return chip, panel


def _apuestas_jugada_html(m: int, filas: list, ko: dict, M_, visible: bool = False) -> str:
    """Una jornada jugada en Apuestas (21/12/2026): la rejilla con los escudos, el marcador final y la recomendada con su cuota
    (sin etiqueta de acertada o fallada), y, al elegir un partido, su billete con «La recomendada» y «Con más cuota» y su resultado.
    Solo salen los partidos que tuvieron recomendación. Sin recuentos ni porcentajes de acierto."""
    pk = _picks_jugadas(M_)
    filas = sorted(filas, key=lambda r: (ko.get(r.match_id) if ko.get(r.match_id) is not None else pd.Timestamp(r.date).tz_localize("Europe/Madrid"), r.home))
    chips, panels = "", ""
    n = 0
    for r in filas:
        rec = recomendacion_jugada_html(r.match_id, r.home, r.away, M_)
        if not rec:
            continue
        c_, p_ = _apuesta_jugada_pieza(r, rec, ko, M_, pk, n == 0)
        chips += c_; panels += p_; n += 1
    return (f"""<div class="ad" data-ad="a{m}"{'' if visible else ' hidden'} data-n="{n}" data-cif="{'partido con recomendación' if n == 1 else 'partidos con recomendación'} en la jornada {m}">
<section><div class="sub-h"><h2>Jornada {m} · elige un partido</h2></div>
{_apks(chips)}
{panels}
</section>
</div>""")


def leaders_html(matches: pd.DataFrame) -> str:
    """Debajo de la clasificación: goleadores, asistentes y rachas de la temporada."""
    from . import crests
    season = matches[matches.played].season.max()
    played = matches[matches.played & (matches.season == season)].sort_values("date")
    out = ""
    try:
        ps = db.load_table("player_stats")
        ps = nombres.un_nombre(ps[ps.match_id.isin(set(played.match_id))])
        def top(col, title, unit):
            q = ps.assign(pid=ps.player_id.fillna(ps.player)).sort_values("match_id")
            # mismo orden que en Estadísticas: a igualdad, más goles, más asistencias y menos minutos
            g = (q.groupby("pid").agg(player=("player", "last"), team=("team", "last"), v=(col, "sum"), g_=("totalGoals", "sum"), a_=("goalAssists", "sum"), mn_=("minutes", "sum"))
                 .sort_values(["v", "g_", "a_", "mn_", "player"], ascending=[False, False, False, True, True]))
            g = g[g.v > 0].head(5)
            if g.empty:
                return ""
            filas = list(g.iterrows())
            pid0, x0 = filas[0]   # opción A de los bocetos del 9/12/2026: el líder en grande, en bloque azul
            lider = (f"<a class='ld-top' href='#j/{_pid(pid0)}' aria-label='{e(x0.player)}, {int(x0.v)} {unit}'><span class='ld-cr'>{crests.img(x0.team, 50)}</span>"
                     f"<span class='ld-nm'><b>{e(_acentos(x0.player, pid0))}</b><small>{e(nombres.corto(x0.team))}</small></span><span class='ld-v'>{int(x0.v)}<small>{unit}</small></span></a>")
            li = "".join(f"<li><span class='n'>{i}</span>{crests.img(x.team, 16)}<a class='pl' href='#j/{_pid(pid)}'>{e(_acentos(x.player, pid))}</a><em>{int(x.v)}</em></li>"
                         for i, (pid, x) in enumerate(filas[1:], 2))
            return (f"<div class='box ldr ld1'><h4>{title}<span>{unit}</span></h4>{lider}<ol>{li}</ol>"
                    f"<a class='ldr-more' href='#v-estadisticas' data-st-q='{'Goleadores' if col == 'totalGoals' else 'Asistentes'}'>Todas las estadísticas →</a></div>")
        out += top("totalGoals", "Pichichi", "goles") + top("goalAssists", "Asistencias", "asist.")
    except Exception:
        pass
    # rachas en curso
    res = {}
    for r in played.itertuples():
        for t, gf, ga in ((r.home, r.fthg, r.ftag), (r.away, r.ftag, r.fthg)):
            res.setdefault(t, []).append("G" if gf > ga else ("E" if gf == ga else "P"))
    def run(seq, ok):
        n = 0
        for x in reversed(seq):
            if x not in ok:
                break
            n += 1
        return n
    from .equipos import tslug
    items, mejores = [], {}
    for lab, ok, word in (("Sin perder", "GE", "sin perder"), ("Ganando", "G", "victorias seguidas"),
                          ("Sin ganar", "EP", "sin ganar"), ("Perdiendo", "P", "derrotas seguidas")):
        top = sorted(((run(res[t], ok), t) for t in res), key=lambda x: (-x[0], x[1]))[:3] if res else []
        top = [(n, t) for n, t in top if n >= 3]
        if not top:
            continue
        up = "G" in ok
        mejores[lab] = top[0]
        filas = ""
        for n, t in top:
            chips = "".join(f"<i class='f{k}'></i>" for k in res[t][-n:][-12:])
            filas += (f"<a class='rc-t' href='#{tslug(t)}'>{crests.img(t, 24)}<b>{e(nombres.corto(t))}</b>"
                      f"<span class='rc-c'>{chips}</span><em>{n}</em></a>")
        sub = "" if word.lower() == lab.lower() else f"<small>{word}</small>"   # «Sin perder · sin perder» repetía el título
        items.append(f"<div class='rc {'up' if up else 'dn'}'><h5>{lab}{sub}</h5>{filas}</div>")
    if items:
        # B3 (20/12/2026): una línea a la vista con lo principal, la mejor y la peor racha («Barça, 8 victorias seguidas · Málaga, 17 sin ganar»)
        out += (f"<div class='box ldr rcs'><h4>Rachas<span>partidos seguidos</span></h4>"
                f"{''.join(items)}</div>")   # 21/12/2026: abiertas, sin botón
    out += estados_css(matches)   # 21/12/2026: «A una amarilla» ya no sale en Jornada (va en la ficha de cada partido)
    return out


def estados_css(matches: pd.DataFrame) -> str:
    """W16 de la investigación de webs (aprobado el 18/12/2026): un icono junto al nombre de cada jugador en todas las
    listas del panel (Pichichi, tablas de Estadísticas, comparador, fichas): «+» si está lesionado y «S» si está
    sancionado; el «!» de apercibido, solo en la ficha de un partido sin jugar (22/12/2026). Va en CSS (una regla por jugador sobre su enlace #j/…), sin recorrer la
    página. Las dudas no salen: solo apuntamos bajas confirmadas."""
    from . import bajas as BJ, sanciones
    try:
        st = sanciones.status(matches)
    except Exception:
        return ""
    hoy = pd.Timestamp.now().normalize()
    pid = lambda n, t: (re.search(r"href='#j/([^']+)'", jl(n, t)) or [None, None])[1]
    les, san, ape = set(), set(), set()
    from . import fichajes as _fc
    for b in _fc.sin_idos(BJ.load()):
        if not BJ.sigue(b, hoy):
            continue
        k = pid(b.get("jugador"), b.get("equipo"))
        if k:
            (san if re.search(r"sanci|roja|amarilla", str(b.get("motivo", "")).lower()) else les).add(k)
    for t, d in st.items():
        for w in d.get("sancionados", []):
            k = pid(w["jugador"], t)
            if k:
                san.add(k)
        for w in d.get("apercibidos", []):
            k = pid(w["jugador"], t)
            if k:
                ape.add(k)
    ape -= san | les
    san -= les
    # en la plantilla el icono va pegado al nombre (no al final de la caja); y nunca con la zona de toque de 44 px del móvil,
    # que también usa ::after y lo dejaba flotando encima de la línea (repaso del 18/12/2026)
    sel = lambda S: ",".join(f"a.pl[href='#j/{k}']::after,a.pj[href='#j/{k}'] .pj-t>b::after" for k in sorted(S))
    css = ""
    if les:
        css += (sel(les) + "{content:'+';content:'+' / 'Lesionado';position:static!important;inset:auto!important;display:inline-grid;place-items:center;width:13px;height:13px;margin-left:5px;"
                "border-radius:50%;background:#c0392b;color:#fff;font:700 11px/1 var(--display);vertical-align:1px;text-decoration:none}")
    # 22/12/2026 (pedido del usuario): el «!» de apercibido solo dentro de la ficha de un partido sin jugar (Primera y
    # Segunda: section id «p-…» sin «-final»; Liga F: id «f-…» sin la clase «jugada»), nunca en rankings ni fichas de equipo
    previa = ":is(section.detail[id^='p-']:not([id$='-final']),section.detail[id^='f-']:not(.jugada)) "
    sel_ape = lambda S: ",".join(previa + x for x in sel(S).split(","))
    for S, ch, bg, fg, alt, donde in ((san, "S", "#7d2318", "#fff", "Sancionado", sel),
                                      (ape, "!", "#f0b23e", "#12263a", "A una amarilla de la sanción", sel_ape)):
        if S:
            css += (donde(S) + f"{{content:'{ch}';content:'{ch}' / '{alt}';position:static!important;inset:auto!important;display:inline-grid;place-items:center;width:13px;height:13px;margin-left:5px;"
                    f"border-radius:50%;background:{bg};color:{fg};font:700 {10 if ch == 'S' else 11}px/1 var(--display);vertical-align:1px;text-decoration:none}}")
    if not css:
        return ""
    return ("<style>" + css + ":is(.bjc,.bjap,.apc,.fe-st-s,section.detail[id$='-final'],section.detail[id^='cr-'],section.detail.jugada) a.pl::after,"
            ":is(.bjc,.bjap,.apc,.fe-st-s,section.detail[id$='-final'],section.detail[id^='cr-'],section.detail.jugada) a.pj .pj-t>b::after{display:none!important}</style>")


def apercibidos_liga_html(matches: pd.DataFrame) -> str:
    """W9 de la investigación de webs (aprobado el 18/12/2026, «Apercibidos de toda la liga»): equipo por equipo, los
    habituales a una amarilla de la sanción y contra quién juegan el próximo partido. Sale del mismo recuento que «A una
    amarilla» de cada ficha (contrastado con las actas)."""
    from . import crests, sanciones
    from .equipos import tslug
    try:
        st = sanciones.status(matches)
    except Exception:
        return ""
    pend = matches[~matches.played.astype(bool)].sort_values("date")
    filas = []
    for t in sorted(st, key=lambda x: nombres.corto(x)):
        L = [w for w in st[t].get("apercibidos", []) if w.get("titularidades", 0) >= 0.3]
        if not L:
            continue
        q = pend[(pend.home == t) | (pend.away == t)]
        riv = ""
        if len(q):
            z = q.iloc[0]
            o = z.away if z.home == t else z.home
            riv = f"<small>Próximo: {'en casa' if z.home == t else 'fuera'} contra {e(nombres.el(o))}</small>"
        js = "".join(f"<span class='apc-j'>{jl(w['jugador'], t)}</span>" for w in L[:6])
        filas.append(f"<div class='apc-t'><a class='apc-e' href='#{tslug(t)}'>{crests.img(t, 24)}<b>{e(nombres.corto(t))}</b></a>{riv}<div class='apc-js'>{js}</div></div>")
    if not filas:
        return ""
    # B3 (20/12/2026): a la vista, cuántos son y los equipos que juegan primero
    _con = {t for t in st if any(w.get("titularidades", 0) >= 0.3 for w in st[t].get("apercibidos", []))}
    _nj = sum(len([w for w in st[t].get("apercibidos", []) if w.get("titularidades", 0) >= 0.3][:6]) for t in _con)
    _pri = []
    for z in pend.itertuples():
        for t in (z.home, z.away):
            if t in _con and t not in _pri:
                _pri.append(t)
        if len(_pri) >= 2:
            break
    _res = f"{_nj} jugadores a una amarilla de la sanción en {len(_con)} equipos" if _nj != 1 else f"Un jugador a una amarilla de la sanción"
    if _pri:
        _res += " · Juegan primero: " + " y ".join(f"<a class='tx-a' href='#{tslug(t)}'>{e(nombres.corto(t))}</a>" for t in _pri[:2])
    return (f"<div class='box ldr apc'><h4>A una amarilla<span>apercibidos</span></h4>"
            + _pleg("Ver los apercibidos", "".join(filas) + "<p class='apc-n'>Jugadores habituales a los que una amarilla más les cuesta un partido de sanción.</p>", _res) + "</div>")


CRON_NEEDED: set = set()


def last_meeting(home: str, away: str, exclude: str = ""):
    m = MATCHES_REF.get("m")
    g = m[m.played & (m.match_id != exclude) & (((m.home == home) & (m.away == away)) | ((m.home == away) & (m.away == home)))].sort_values("date")
    return g.iloc[-1] if len(g) else None


def _summary(match_id: str) -> dict | None:
    import json as _json
    from . import players
    eid = _espn_event(match_id)
    if not eid:
        return None
    pth = players.CACHE / f"sum_{eid}.json"
    try:
        return _json.loads(pth.read_text(encoding="utf-8")) if pth.exists() else None
    except Exception:
        return None


def meeting_link_ligero(pm) -> str:
    """Como meeting_link, pero sin pedir nuestra crónica: la ficha del partido si es de esta temporada y, si no, ESPN."""
    if pm is None:
        return "Sin precedentes recientes"
    txt = f"{e(pm.home)} {int(pm.fthg)}-{int(pm.ftag)} {e(pm.away)} · {pm.date:%m/%Y}"
    m = MATCHES_REF.get("m")
    if m is not None and pm.season == m[m.played].season.max():
        return f"<a class='hl' href='#{slug(pm.match_id)}-final'>{txt} <span>Ver el partido →</span></a>"   # la ficha de la temporada, no el archivo (21/12/2026)
    eid = _espn_event(pm.match_id)
    return (f"<a class='hl' href='https://www.espn.com/soccer/match/_/gameId/{eid}' target='_blank' rel='noopener'>{txt} <span>Ver crónica →</span></a>"
            if eid else txt)


def meeting_link(pm) -> str:
    """Enlace al último enfrentamiento: nuestra página de crónica si tenemos el resumen; si no, ESPN."""
    if pm is None:
        return "Sin precedentes recientes"
    txt = f"{e(pm.home)} {int(pm.fthg)}-{int(pm.ftag)} {e(pm.away)} · {pm.date:%m/%Y}"
    if _summary(pm.match_id):
        CRON_NEEDED.add(pm.match_id)
        return f"<a class='hl' href='#cr-{slug(pm.match_id)[2:]}'>{txt} <span>Ver crónica →</span></a>"
    eid = _espn_event(pm.match_id)
    return (f"<a class='hl' href='https://www.espn.com/soccer/match/_/gameId/{eid}' target='_blank' rel='noopener'>{txt} <span>Ver crónica →</span></a>"
            if eid else txt)


def old_match_html(mid: str) -> str:
    """Página de crónica de un partido pasado con los datos de ESPN: goles, tarjetas, onces y estadísticas."""
    from . import crests
    d = _summary(mid)
    m = MATCHES_REF.get("m")
    r = m[m.match_id == mid]
    if d is None or r.empty:
        return ""
    r = r.iloc[0]
    side = {}
    for c in d["header"]["competitions"][0]["competitors"]:
        side[c["team"]["displayName"]] = c.get("homeAway")
    ev = []
    for k in d.get("keyEvents", []):
        t = k["type"]["text"]
        if t == "Substitution":
            continue
        who = (k.get("participants") or [{}])[0].get("athlete", {}).get("displayName", "")
        ic = "<i class='lu-g' title='Gol'></i>" if "Goal" in t or "Penalty" in t else ("<i class='lu-tr' title='Roja'></i>" if "Red" in t else "<i class='lu-ta' title='Amarilla'></i>")
        extra = " (p.)" if "Penalty" in t else (" (p.p.)" if "Own" in t else "")
        h = side.get((k.get("team") or {}).get("displayName")) == "home"
        ev.append(f"<li class='{'h' if h else 'a'}'><span class='mn'>{e((k.get('clock') or {}).get('displayValue', ''))}</span><span class='ic'>{ic}</span><b>{jl(who, r.home if h else r.away)}{extra}</b></li>")
    stats = {}
    for t in d.get("boxscore", {}).get("teams", []):
        stats[t.get("homeAway") or side.get(t["team"]["displayName"])] = {x["name"]: x["displayValue"] for x in t["statistics"]}
    rows = ""
    for key, lab in (("possessionPct", "Posesión (%)"), ("totalShots", "Tiros"), ("shotsOnTarget", "Tiros a puerta"), ("wonCorners", "Córners"),
                     ("foulsCommitted", "Faltas"), ("yellowCards", "Amarillas"), ("redCards", "Rojas"), ("offsides", "Fueras de juego"), ("saves", "Paradas")):
        a, b = stats.get("home", {}).get(key), stats.get("away", {}).get(key)
        if a is None and b is None:
            continue
        try:
            fa, fb = float(a), float(b); tot = (fa + fb) or 1
            bar = f"<span class='bars'><i class='ba' style='width:{100 * fa / tot:.0f}%'></i><i class='bb' style='width:{100 * fb / tot:.0f}%'></i></span>"
        except (TypeError, ValueError):
            bar = "<span class='bars'></span>"
        rows += f"<div class='cmp-r'><span class='va'>{e(str(a))}</span>{bar}<span class='vb'>{e(str(b))}</span><small>{lab}</small></div>"
    xi = ""
    for ro in d.get("rosters", []):
        st = [p["athlete"]["displayName"] for p in ro["roster"] if p.get("starter")]
        xi += f"<div><h4 class='an-h'>{e(ro['team']['displayName'])}{(' · ' + e(ro.get('formation'))) if ro.get('formation') else ''}</h4><ol class='xi'>" + "".join(f"<li>{jl(x, r.home if side.get(ro['team']['displayName']) == 'home' else r.away)}</li>" for x in st) + "</ol></div>"
    eid = _espn_event(mid)
    n_goals = sum(1 for x in ev if "lu-g" in x)
    if n_goals < int(r.fthg) + int(r.ftag):
        pass   # sin aviso técnico de goles sin autor (12/12/2026)
    return f"""<section class="detail" id="cr-{slug(mid)[2:]}" style="{cc_style(r.home, r.away)}" hidden>
  <a class="back" href="#inicio">← Todos los partidos</a>
  {match_banner(r.home, r.away, f"<span class='msc'>{int(r.fthg)}-{int(r.ftag)}</span>", f"{fdate(r.date)} · Temporada {e(str(r.season))}")}
  <div class="dgrid"><div class="dcol"><div class="panel"><h3>El partido</h3><ul class="tl">{''.join(ev) or '<li>Sin goles ni tarjetas registrados.</li>'}</ul></div>
    <div class="panel cmp"><h3>Estadísticas</h3>{cmp_head(r.home, r.away) if rows else ""}{rows}</div></div>
    <div class="dcol"><div class="panel"><h3>Alineaciones</h3><div class="xis">{xi}</div></div></div></div>
  {f'<p class="note">Datos: ESPN · <a href="https://www.espn.com/soccer/match/_/gameId/{eid}" target="_blank" rel="noopener">ver en ESPN</a></p>' if eid else ''}
</section>"""


def ficha_extra(home: str, away: str, mid: str) -> str:
    """Bloque «último enfrentamiento + en la prensa» de la ficha (lo mismo que el partido de la jornada)."""
    pm = last_meeting(home, away, mid)
    news, link = _headline(home, away)
    cells = [("Último enfrentamiento", meeting_link(pm))]
    if news:
        cells.append(("En la prensa", (f"<a class='hl' href='{e(link)}' target='_blank' rel='noopener'>«{e(news)}» <span>Leer →</span></a>"
                                       if link.startswith("http") else f"«{e(news)}»")))
    return "<div class='fx-extra'>" + "".join(f"<div><small>{k}</small>{v}</div>" for k, v in cells) + "</div>"


PALETTE = {"La recomendada": "#2563b8", "Con más cuota": "#7c3aed", "Seguras": "#1f4e86", "Combinadas del partido": "#5fb3c9", "Combinadas de varios": "#b7791f", "Simples con valor": "#2e7d4f"}


def _group_ptype(t: str) -> str:
    return ("Seguras" if t == "seguro" else "Combinadas del partido" if t.startswith("partido") else
            "Combinadas de varios" if t.startswith("combinada") else "Simples con valor" if t == "valor" else t)


# Paleta categórica validada (skill dataviz: banda de luminosidad, croma, separación con daltonismo y sin él), en
# orden fijo. Los tonos con poco contraste sobre blanco van siempre con su nombre al final de la línea.
CAT = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]


def _ticks(lo: float, hi: float, n: int = 5) -> list:
    """Marcas redondas del eje (1, 2 o 5 por potencia de diez)."""
    raw = (hi - lo) / max(n - 1, 1)
    if raw <= 0:
        return [lo]
    mag = 10 ** np.floor(np.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    t0 = np.ceil(lo / step) * step
    return [float(t) for t in np.arange(t0, hi + step * 1e-6, step)]


def line_svg(series: dict, xlabels: list, unit: str = "", h: int = 260, colors: dict | None = None, zero: bool = True,
             fmt=None, tips: list | None = None, escudos: bool = False, w: int = 760) -> str:
    """Gráfico de líneas a escala: una sola escala, línea del cero, nombre de cada serie al final de su línea,
    leyenda y, al pasar el dedo o el ratón por una jornada, los valores de todas las series."""
    fmt = fmt or (lambda v: f"{0.0 if abs(v) < .5 else v:,.0f}{unit}".replace(",", "."))
    W, L, R, T, B = w, 48, 118, 14, 30   # w menor = texto más grande cuando el gráfico va en media columna o en móvil
    if not escudos:   # la etiqueta del final de cada línea («Nuestro modelo 0,962») no se corta: el margen se ajusta a la más larga
        lmax = max((len(f"{nombres.corto(k)} {fmt(v[-1][1])}") for k, v in series.items() if v), default=0)
        R = int(min(max(R, 23 + 7.2 * lmax + 8), W * .42))
    ys = [y for v in series.values() for _, y in v] + ([0] if zero else [])
    lo, hi = min(ys), max(ys)
    if hi - lo < 1e-9:
        hi = lo + 1
    pad = (hi - lo) * .08
    lo, hi = (max(lo - pad, 0) if lo >= 0 else lo - pad), hi + pad   # sin negativos si no los hay (puntos, tiros)
    n = max(len(xlabels) - 1, 1)
    X = lambda i: L + (W - L - R) * i / n
    Y = lambda v: T + (h - T - B) * (1 - (v - lo) / (hi - lo))
    ticks = _ticks(lo, hi, 6) if escudos else np.linspace(lo, hi, 5)
    dec = 0 if hi - lo >= 5 else (1 if hi - lo >= 0.5 else (2 if hi - lo >= 0.05 else 3))   # decimales del eje según el rango
    if not escudos and dec == 0:     # cifras enteras: marcas enteras y redondas (con 0..7 salían «2, 3, 5» a 1,75 de distancia)
        raw = (hi - lo) / 5
        mag = 10 ** max(0, int(np.floor(np.log10(max(raw, 1)))))
        step = next(k * mag for k in (1, 2, 5, 10) if k * mag >= raw)
        ticks = [float(t) for t in np.arange(np.ceil(lo / step) * step, hi + 1e-9, step)]
    grid = "".join(f"<line x1='{L}' x2='{W - R}' y1='{Y(t):.1f}' y2='{Y(t):.1f}' class='g'/><text x='{L - 6}' y='{Y(t) + 4:.1f}' text-anchor='end'>"
                   + f"{0.0 if abs(t) < .5 * 10 ** -dec else t:,.{dec}f}".replace(",", "_").replace(".", ",").replace("_", ".") + f"{unit}</text>" for t in ticks)
    zline = f"<line x1='{L}' x2='{W - R}' y1='{Y(0):.1f}' y2='{Y(0):.1f}' class='z'/>" if zero else ""
    every = 1 if sum(1 for l in xlabels if l) <= 14 else max(1, len(xlabels) // 8)
    xl = "".join(f"<text x='{X(i):.1f}' y='{h - 8}' text-anchor='middle'>{e(str(l))}</text>" for i, l in enumerate(xlabels) if l and i % every == 0)
    col = lambda k: (colors or {}).get(k) or PALETTE.get(k, "#555")
    lines = "".join(f"<polyline class='ln' pathLength='1' fill='none' stroke='{col(k)}' stroke-width='2' stroke-linejoin='round' stroke-linecap='round' "
                    f"points='{' '.join(f'{X(i):.1f},{Y(y):.1f}' for i, y in v)}'/>" for k, v in series.items())
    # nombre al final de cada línea (texto en color de texto; el punto de color lleva la identidad), sin solaparse
    ends = sorted(((Y(v[-1][1]), k, X(v[-1][0]), v[-1][1]) for k, v in series.items() if v), key=lambda x: x[0])
    placed = []
    for y, *_ in ends:
        y_ = max(y, placed[-1] + 17) if placed else y
        placed.append(y_)
    if escudos:   # escudo del equipo al final de su línea (capa HTML sobre el SVG) y su cifra
        from . import crests
        placed = []
        for y, *_ in ends:
            placed.append(max(y, placed[-1] + 22) if placed else y)
        ends_html = "".join(f"<circle cx='{x:.1f}' cy='{y:.1f}' r='4' fill='{col(k)}' stroke='#fff' stroke-width='2'/>"
                            f"<line x1='{x + 5:.1f}' y1='{y:.1f}' x2='{W - R + 6}' y2='{y_:.1f}' stroke='{col(k)}' stroke-width='1' opacity='.5'/>"
                            f"<text x='{W - R + 34}' y='{y_ + 5:.1f}' class='el'><tspan class='ev'>{e(fmt(val))}</tspan></text>"
                            for (y, k, x, val), y_ in zip(ends, placed))
        capa = "".join(f"<span class='lc-cr' style='left:{100 * (W - R + 8) / W:.2f}%;top:{100 * y_ / h:.2f}%;width:{100 * 21 / W:.2f}%' title='{e(k)}'>"
                       f"{crests.img(k, 22)}</span>" for (y, k, x, val), y_ in zip(ends, placed))
    else:
        capa = ""
        ends_html = "".join(f"<circle cx='{x:.1f}' cy='{y:.1f}' r='4' fill='{col(k)}' stroke='#fff' stroke-width='2'/>"
                            f"<rect x='{W - R + 8}' y='{y_ - 5:.1f}' width='10' height='10' rx='2' fill='{col(k)}'/>"
                            f"<text x='{W - R + 23}' y='{y_ + 4:.1f}' class='el'>{e(nombres.corto(k))} <tspan class='ev'>{e(fmt(val))}</tspan></text>"
                            for (y, k, x, val), y_ in zip(ends, placed))
    # capa de lectura: una franja por punto del eje con los valores de todas las series
    by_i = {}
    for k, v in series.items():
        for i, y in v:
            by_i.setdefault(i, []).append((y, k))
    cw = (W - L - R) / max(n, 1)
    hov = "".join(f"<rect class='hv' x='{X(i) - cw / 2:.1f}' y='{T}' width='{cw:.1f}' height='{h - T - B}'><title>"
                  f"{e(str((tips or xlabels)[i]) if i < len(tips or xlabels) and (tips or xlabels)[i] else f'Punto {i + 1}')}: "
                  + e(" · ".join(f"{nombres.corto(k)} {fmt(y)}" for y, k in sorted(vals, key=lambda x: -x[0])))
                  + "</title></rect>" for i, vals in sorted(by_i.items()))
    leg = "".join(f"<span><i style='background:{col(k)}'></i>{e(nombres.corto(k))}</span>" for k in series)
    if escudos:   # la leyenda va en los escudos: abajo, solo los nombres en el mismo orden de la clasificación
        from . import crests
        leg = "".join(f"<span><i style='background:{col(k)}'></i>{e(nombres.corto(k))}</span>"
                      for k in sorted(series, key=lambda k: -series[k][-1][1]))
    return (f"<figure class='lchart{' lc-esc' if escudos else ''}'><div class='lc-box'><svg viewBox='0 0 {W} {h}' role='img' aria-label='{e(', '.join(series))}'>"
            f"{grid}{zline}{lines}{ends_html}{hov}{xl}</svg>{capa}</div>"
            f"<figcaption>{leg}</figcaption></figure>")


def resultados_html(R, autopsy, det) -> str:
    """Pestaña Resultados: qué ha pasado con lo que recomendamos, en cifras y gráficos, explicado."""
    out = []
    # 1. en vivo
    lv = recap.valid_live_picks(MATCHES_REF["m"])
    n_est = 0
    if not lv.empty:
        rec_ = es_recomendada(lv, recap.REC_DESDE)   # solo lo publicado con el criterio actual
        fin = lv.result.isin(["win", "lose"])
        n_est = int((~rec_ & fin).sum())
        lv = lv[rec_ & fin].copy()
    if not lv.empty:
        lv["g"] = lv.ptype.map(recap.REC_NOMBRE)
        n, w, ex, pr = len(lv), int((lv.result == "win").sum()), float(lv.prob.sum()), float(lv.profit.sum())
        tiles = (f"<div><b>{n}</b><span>apuestas resueltas</span></div><div><b>{w}<small>/{n}</small></b><span>acertadas · esperado {ex:.1f}</span></div>".replace(".", ",", 0)
                 + f"<div><b class='{'pos' if pr >= 0 else 'neg'}'>{_sg(pr)}</b><span>unidades ganadas</span></div>"
                 + f"<div><b class='{'pos' if pr >= 0 else 'neg'}'>{_sg(100 * pr / n, 0, '%')}</b><span>rentabilidad</span></div>")
        rows = ""
        for g_, d in lv.groupby("g"):
            p_ = float(d.profit.sum())
            rows += (f"<tr><td class='l'><i class='dot' style='background:{PALETTE.get(g_, '#555')}'></i>{e(g_)}</td><td>{len(d)}</td>"
                     f"<td>{int((d.result == 'win').sum())} <span class='nd'>({f'{d.prob.sum():.1f}'.replace('.', ',')})</span></td><td>{_c(d.odds.mean())}</td>"
                     f"<td class='{'pos' if p_ >= 0 else 'neg'}'>{_sg(p_)}</td></tr>")
        # lista de todas las apuestas resueltas (qué eran y cómo salieron)
        import json as _json
        info = MATCHES_REF["m"].set_index("match_id")
        filas = ""
        for x in lv.sort_values("created_at", ascending=False).itertuples():
            try:
                legs = _json.loads(x.legs)
            except Exception:
                legs = []
            mid = x.match_id if isinstance(x.match_id, str) and x.match_id in info.index else (legs[0]["match_id"] if legs else None)
            r_ = info.loc[mid] if mid in info.index else None
            hh, aa = (r_.home, r_.away) if r_ is not None else ("local", "visitante")
            sel = " + ".join(e(_sel_text(l["market"], l["outcome"], hh, aa) if l["market"] in mk.BY_KEY else l["market"]) for l in legs)
            partido = (f"<a href='#{slug(mid)}-final'>{e(r_.home)} {int(r_.fthg)}-{int(r_.ftag)} {e(r_.away)}</a>"
                       if r_ is not None and r_.fthg == r_.fthg and not x.ptype.startswith("combinada") else
                       ("Varios partidos" if x.ptype.startswith("combinada") else "–"))
            filas += (f"<tr><td class='l'>{pd.Timestamp(r_.date if r_ is not None else x.created_at):%d/%m}</td><td class='l'>{partido}</td>"
                      f"<td class='l'>{e(x.g)}</td><td class='l'>{sel}</td><td>{_c(x.odds)}</td><td>{pct(x.prob)}</td>"
                      f"<td><span class='{'res-win' if x.result == 'win' else 'res-lose'}'>{'✓' if x.result == 'win' else '✗'}</span></td></tr>")
        # por tipo de selección: la simple y cada pata de la combinada cuentan una vez, con su propia probabilidad
        tipos, settled_ = {}, {}
        for x in lv.itertuples():
            try:
                legs = _json.loads(x.legs)
            except Exception:
                legs = []
            for l in legs:
                rl = _leg_result(l, info, settled_)
                if rl not in ("win", "lose"):
                    continue
                t_ = tipos.setdefault(mk.BY_KEY[l["market"]].group if l["market"] in mk.BY_KEY else "Otros", [0, 0, 0.0])
                t_[0] += 1; t_[1] += rl == "win"; t_[2] += float(l.get("prob") or 0)
        por_tipo = ""
        if tipos:
            tr_ = ""
            for g_, (n_, w_, ex_) in sorted(tipos.items(), key=lambda kv: -kv[1][0]):
                st = "pos" if w_ - ex_ >= 1 else ("neg" if ex_ - w_ >= 1 else "")
                tr_ += (f"<tr><td class='l'>{e(g_)}</td><td>{n_}</td><td>{w_}</td><td>{f'{ex_:.1f}'.replace('.', ',')}</td>"
                        f"<td class='{st}'>{f'{round(w_ - ex_, 1) + 0.0:+.1f}'.replace('.', ',')}</td></tr>")
            por_tipo = ("<h3 class='an-h' id='int-tipos'>Por tipo de selección</h3><p class='lead2'>Cada selección cuenta una vez: la apuesta simple y cada una de las "
                        "que forman la combinada del partido. «Dif.» es la diferencia entre las que salieron y las que esperábamos.</p>"
                        "<div class='tbl-wrap'><table class='t-comp'><thead><tr><th class='l'>Tipo</th><th>Total</th><th>Salieron</th><th>Esperadas</th>"
                        f"<th>Dif.</th></tr></thead><tbody>{tr_}</tbody></table></div>")
        # jornada a jornada: las que salieron frente a las que esperábamos, acumulado, un gráfico por tipo
        evol = ""
        jor_ = pd.to_numeric(info.matchday, errors="coerce")
        def _mid(x):
            if isinstance(x.match_id, str) and x.match_id in info.index:
                return x.match_id
            try:
                return _json.loads(x.legs)[0]["match_id"]
            except Exception:
                return None
        ev = lv.assign(mid=[_mid(x) for x in lv.itertuples()])
        ev = ev[ev.mid.isin(info.index)]
        ev = ev.assign(md=ev.mid.map(jor_), fecha=ev.mid.map(info.date)).dropna(subset=["md"])
        if not ev.empty:
            orden = sorted(int(j) for j in ev.md.unique())   # en orden de jornada: un aplazado no desordena el eje («Inicio, J17, J13»)
            num = lambda v: f"{v:.1f}".rstrip("0").rstrip(".").replace(".", ",")
            graf = ""
            for t_ in recap.REC_TIPOS:
                d = ev[ev.ptype == t_]
                if d.empty:
                    continue
                nom = recap.REC_NOMBRE[t_]
                sal, esp, cw, ce = [(0, 0.0)], [(0, 0.0)], 0.0, 0.0
                for i, j in enumerate(orden, 1):
                    g = d[d.md == j]
                    cw += float((g.result == "win").sum()); ce += float(g.prob.sum())
                    sal.append((i, cw)); esp.append((i, ce))
                graf += (f"<div class='ev-c'><h4>{e(nom)}</h4>"
                         + line_svg({"Salieron": sal, "Esperadas": esp}, ["Inicio"] + [f"J{j}" for j in orden], "", 220,
                                    {"Salieron": PALETTE.get(nom, "#2563b8"), "Esperadas": "#7b8794"}, fmt=num,
                                    tips=["Antes de empezar"] + [f"Tras la jornada {j}" for j in orden], w=500) + "</div>")
            if graf:
                evol = ("<h3 class='an-h' id='int-evol'>Jornada a jornada</h3><p class='lead2'>Apuestas que han salido, sumadas jornada a jornada, "
                        "frente a las que esperábamos según su probabilidad. Si la línea de color va por encima de la gris, vamos mejor de lo previsto. "
                        "Un aplazado cuenta en la jornada a la que pertenece.</p>"
                        f"<div class='ev-g'>{graf}</div>")
        # combinadas del partido falladas: ¿por una sola selección? ¿de qué tipo?
        comb = lv[(lv.ptype == "partido2") & (lv.result == "lose")]
        una, n_una = {}, 0
        for x in comb.itertuples():
            try:
                legs = _json.loads(x.legs)
            except Exception:
                continue
            mal = [l for l in legs if _leg_result(l, info, settled_) == "lose"]
            if len(mal) == 1:
                n_una += 1
                g_ = mk.BY_KEY[mal[0]["market"]].group if mal[0]["market"] in mk.BY_KEY else "Otros"
                una[g_] = una.get(g_, 0) + 1
        if len(comb):
            por_tipo += (f"<h3 class='an-h' id='int-una'>Combinadas falladas</h3><p class='lead2'>De las {len(comb)} combinadas «con más cuota» que "
                         f"no salieron, {n_una} {'cayó' if n_una == 1 else 'cayeron'} por una sola selección"
                         + (": " + ", ".join(f"{e(k.lower())} ({v})" for k, v in sorted(una.items(), key=lambda kv: -kv[1])) if una else "")
                         + (". En el resto fallaron dos o más." if n_una < len(comb) else ".") + "</p>")
        lista = (f"<details class='ap-list'><summary>Ver las {n} apuestas, una a una</summary><div class='tbl-wrap'><table>"
                 "<thead><tr><th class='l'>Fecha</th><th class='l'>Partido</th><th class='l'>Tipo</th><th class='l'>Qué era</th>"
                 f"<th>Cuota est.</th><th>Prob.</th><th></th></tr></thead><tbody>{filas}</tbody></table></div></details>")
        out.append(f"""<section><div class="sub-h"><h2>Desde que publicamos</h2></div>
<p class="lead2">Una unidad a cada recomendación {"calculada" if config.SEGUNDA else "publicada"} antes del partido: <b>la recomendada</b> (simple, cuota 1,50-1,80) y
<b>con más cuota</b> (combinada del partido, 2,00-2,50). Contamos desde el 1 de diciembre, cuando cambiamos a este criterio{"; en el panel de Segunda se enseñan desde el 6 de diciembre" if config.SEGUNDA else ""}. Aún son
pocas y pesa mucho la suerte.</p>
<div class="np-box big4">{tiles}</div>{lista}
<div class="tbl-wrap"><table><thead><tr><th class="l">Tipo</th><th>Apuestas</th><th>Acertadas (esperábamos)</th><th>Cuota media</th><th>Ganancia (unidades)</th></tr></thead><tbody>{rows}</tbody></table></div>{evol}{por_tipo}</section>""")
    if lv.empty:
        out.append("""<section><div class="sub-h"><h2>Desde que publicamos</h2></div>
<p class="lead2">El 1 de diciembre cambiamos el criterio: ahora recomendamos como mucho dos apuestas por partido, <b>la recomendada</b>
(simple, cuota 1,50-1,80) y <b>con más cuota</b> (combinada del partido, 2,00-2,50). El balance empieza a contar con los partidos
que se jueguen a partir de ese día.</p></section>""")
    out.append(combos_interno_html(MATCHES_REF["m"]))
    # 3. por jornada
    if R is not None and not R.empty:
        from . import jornadas
        bars = ""
        for m_, g in R.groupby("jornada"):
            S = jornadas.summarize(g)
            cells = ""
            for lab, ok, n, exv in (("Favoritos", S["fav_ok"], S["partidos"], S["fav_exp"]), ("Tesis", S["tesis_ok"], S["tesis_n"], S["tesis_exp"]),
                                    ("La recomendada", S["seguros_ok"], S["seguros_n"], S["seguros_exp"]), ("Con más cuota", S["combos_ok"], S["combos_n"], S["combos_exp"])):
                if not n:
                    cells += "<td></td>"
                    continue
                st = "up" if ok - exv >= 1 else ("down" if exv - ok >= 1 else "eq")
                cells += (f"<td><div class='mb {st}'><span style='width:{100 * ok / n:.0f}%'></span><em style='left:{min(100, 100 * exv / n):.0f}%'></em></div>"
                          f"<small>{ok}/{n} · esperábamos {f'{exv:.1f}'.replace('.', ',')}</small></td>")
            bars += f"<tr><td class='l'><b>Jornada {m_}</b></td>{cells}</tr>"
        out.append(f"""<section><div class="sub-h"><h2>Jornada a jornada</h2></div>
<p class="lead2">La barra es lo que acertamos y la raya negra, lo que esperábamos. Verde: mejor de lo esperado; rojo: peor.</p>
<div class="tbl-wrap"><table class="jbars"><thead><tr><th class="l">Jornada</th><th>Ganó el favorito</th><th>Previsiones</th><th>La recomendada</th><th>Con más cuota</th></tr></thead><tbody>{bars}</tbody></table></div></section>""")
    # 4. tesis por nivel de confianza
    A = autopsy
    if A is not None and not A.empty and "confianza" in A:
        a = A[A.estado.isin(["acierto", "fallo"])].copy()
        if len(a):
            a["b"] = pd.cut(a.confianza, [0.5, 0.6, 0.7, 0.8, 1.0], labels=["50-60 %", "60-70 %", "70-80 %", "80 % o más"], include_lowest=True)
            rows = ""
            for b_, g in a.groupby("b", observed=True):
                real = (g.estado == "acierto").mean()
                rows += (f"<div class='cal-r'><span>{b_}</span><div class='cal-b'><i style='width:{100 * real:.0f}%'></i><em style='left:{100 * g.confianza.mean():.0f}%'></em></div>"
                         f"<b>{100 * real:.0f}%</b><small>{len(g)} previsiones</small></div>")
            out.append(f"""<section><div class="sub-h"><h2>Las previsiones del analista</h2></div>
<p class="lead2">Si una previsión va con «70 % de confianza», debería cumplirse 7 de cada 10 veces. La barra es lo que se cumplió y la raya, la confianza que pusimos.</p><div class="cal">{rows}</div></section>""")
    out.append(f"<details class='panel'><summary>Partido a partido: todo lo que recomendamos y si salió</summary>{recap_html(det)}</details>")
    return "".join(out)


MESES_L = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def quiniela_interno_html() -> str:
    """Interno: nuestra quiniela de cada jornada frente al resultado, partido a partido (solo Primera)."""
    if config.SEGUNDA:
        return ""
    try:
        from . import quiniela as Q
        from . import crests
        W = Q.resumen_nuestra()
    except Exception as ex:
        print(f"[aviso] quiniela interna: {ex}")
        return ""
    if not W:
        return ""
    bloques = []
    for w in W:
        fecha = pd.Timestamp(w["fecha"])
        celdas = ""
        for f in w["filas"]:
            g = f"{f['goles'][0]}-{f['goles'][1]}" if f.get("goles") else "—"
            est = "ok" if f["hit"] else ("ko" if f["hit"] is False else "pend")
            sig = "".join(f"<i class='{'on' if c == f['real'] else ''}'>{c}</i>" for c in f["signo"]) if f["n"] < 15 else f"<i class='pl'>{e(f['signo'] or '—')}</i>"
            real = f["real"] or ("en juego" if f.get("goles") and not f.get("fin") else "")
            celdas += (f"<li class='{est}'><span class='qi-n'>{f['n'] if f['n'] < 15 else 'P15'}</span>"
                       f"<span class='qi-m'>{crests.img(f['local'], 18)}<b>{e(f['local'])}</b><span class='qi-g'>{g}</span><b>{e(f['visitante'])}</b>{crests.img(f['visitante'], 18)}</span>"
                       f"<span class='qi-s'>{sig}</span><span class='qi-r'>{e(real)}</span></li>")
        esp = f" · esperábamos {w['esperados']:.1f}".replace(".", ",") if w.get("esperados") else ""
        pend = 14 - w["jugados"]
        cab = (f"<b>{w['aciertos']}</b> de {w['jugados']}" + (f" <small>(faltan {pend})</small>" if pend else "")) if w["jugados"] else "<small>sin resultados aún</small>"
        bloques.append(f"<details class='qi'{' open' if not bloques else ''}><summary><span>Jornada del {fecha.day} de {MESES_L[fecha.month - 1]}</span>"
                       f"<span class='qi-t'>{cab}<small>{w['apuestas']} apuestas{esp}</small></span></summary><ol class='qi-l'>{celdas}</ol></details>")
    return ("<p class='note'>Los signos que dejamos antes de cada jornada (con sus dobles) frente al resultado del escrutinio. "
            "Los aciertos cuentan sobre los 14 primeros; el pleno al 15 va aparte.</p>" + "".join(bloques))


def historico_html() -> str:
    """Pestaña Interno: cómo habrían ido las apuestas recomendadas desde la primera temporada probada (simulación)."""
    bt = db.query("SELECT ptype, match_id, legs, created_at, odds, prob, result, profit FROM picks WHERE kind='backtest' AND result IN ('win','lose') "
                  "AND ptype IN ('recomendada', 'partido2')")
    if not bt.empty:
        bt["g"] = bt.ptype.map(recap.REC_NOMBRE)
        bt["m"] = bt.created_at.str[:7]
        months = sorted(bt.m.unique())
        series = {}
        lines_txt = []
        for g_, d in bt.groupby("g"):
            per = d.groupby("m").profit.sum().reindex(months, fill_value=0).cumsum()
            nb = len(d)
            series[g_] = [(i, float(v) / nb * 100) for i, v in enumerate(per.values)]   # % de lo apostado
            acc = (d.result == "win").mean()
            roi = d.profit.sum() / nb
            lines_txt.append(f"<li><i class='dot' style='background:{PALETTE.get(g_, '#555')}'></i><b>{e(g_)}</b>: aciertan el {100 * acc:.0f} % "
                             f"con cuota media {_c(d.odds.mean())}; a la larga, {"ganan" if roi > 0 else "pierden"} un {f"{abs(100 * roi):.1f}".replace(".", ",")} % de lo apostado.</li>")
        desde = months[0][:4]
        xl = [f"{int(m_[:4])}" if m_.endswith("-08") else "" for m_ in months]
        return (f"""<section><div class="sub-h"><h2>Si se hubiera seguido desde {desde}</h2></div>
<p class="lead2">Repetimos cada temporada desde {desde} usando solo lo que se sabía antes de cada partido. La línea es lo ganado o perdido, en % de lo apostado.</p>
{line_svg(series, xl, '%', fmt=lambda v: _sg(v, 1, ' %'), tips=[pd.Timestamp(m_ + '-01').strftime('%m/%Y') for m_ in months])}
<ul class="exp">{''.join(lines_txt)}</ul>
<p class="note">{"Las dos cumplen" if len(series) > 1 else "Cumple"} lo que prometen (aciertan lo que dicen sus porcentajes, o algo más), pero a la cuota estimada el margen de la casa se lleva la ganancia.</p></section>""")
    return ""


def hbars_html(items: list, fmt, title_l: str = "", note: str = "") -> str:
    """Barras horizontales: (etiqueta, valor, valor_ref opcional)."""
    if not items:
        return ""
    mx = max(max(v, r or 0) for _, v, r in items) or 1
    rows = "".join(f"<div class='hb'><span>{e(l)}</span><div class='hb-b'><i style='width:{100 * v / mx:.0f}%'></i>"
                   f"{f'<em style=left:{100 * r / mx:.0f}%></em>' if r is not None else ''}</div><b>{fmt(v)}</b></div>" for l, v, r in items)
    return f"<div class='hbars'>{rows}</div>"


def modelo_html(groups, cal, allp, matches, bt) -> str:
    out = []
    out.append("""<p class="lead2">Tres preguntas para saber cuánto fiarse de nuestros porcentajes.</p>""")
    out.append(f"""<section><div class="sub-h"><h2>1. ¿Sus porcentajes son de fiar?</h2></div>
<p class="lead2">Si decimos «60 %», debería pasar 6 de cada 10 veces. Cada punto junta muchos pronósticos parecidos: cuanto más cerca de la diagonal, más fiables.</p>
<div class="panel calp">{calibration_svg(cal)}</div></section>""")
    out.append(f"""<section><div class="sub-h"><h2>2. ¿Mejora con el tiempo?</h2></div>
<p class="lead2">Cuánto nos equivocamos en cada jornada, comparado con las tres temporadas anteriores.</p>
{progress_html()}</section>""")
    if not bt.empty:
        out.append(f"""<section><div class="sub-h"><h2>3. ¿Sabe más que las casas de apuestas?</h2></div>
{clv_html()}
<div class="panel">{season_svg(allp, matches)}<p class="note">Error en el resultado (1 X 2) de cada temporada: nuestro modelo frente a las cuotas finales de las casas. Cuanto más abajo, mejor.</p></div></section>""")
    out.append(f"<details class='panel'><summary>Revisión de errores de la última jornada</summary>{errores_html()}</details>")
    return "".join(out)


def est_cifras(matches: pd.DataFrame) -> list:
    """Las cifras de la temporada que encabezan Estadísticas."""
    season = matches[matches.played].season.max()
    pl = matches[matches.played & (matches.season == season)]
    if pl.empty:
        return []
    n = len(pl)
    gl = int(pl.fthg.sum() + pl.ftag.sum())
    hw, dd, aw = (pl.fthg > pl.ftag).mean(), (pl.fthg == pl.ftag).mean(), (pl.fthg < pl.ftag).mean()
    cards = (pl[["hy", "ay", "hr", "ar"]].fillna(0).sum(axis=1)).mean()
    o25 = ((pl.fthg + pl.ftag) > 2.5).mean()
    btts = ((pl.fthg > 0) & (pl.ftag > 0)).mean()
    return [(f"{n}", "partidos jugados"), (f"{gl}", f"goles · {gl / n:.2f} por partido".replace(".", ",")),
            (pct(hw), f"ganan los locales · empates {pct(dd)} · visitantes {pct(aw)}"), (pct(o25), "partidos con más de 2,5 goles"),
            (pct(btts), "partidos en que marcan los dos"), (f"{cards:.1f}".replace(".", ","), "tarjetas por partido")]


def liga_cifras(matches: pd.DataFrame) -> dict:
    """Líder, máximo goleador, mejor ataque y partidos jugados de la temporada en curso (para las cabeceras)."""
    season = matches[matches.played].season.max()
    pl = matches[matches.played & (matches.season == season)]
    allm = matches[matches.season == season]
    out = {"jugados": len(pl), "total": len(allm), "equipos": len(set(allm.home) | set(allm.away))}
    pts, gf = {}, {}
    for r in pl.itertuples():
        for t, a_, b_ in ((r.home, r.fthg, r.ftag), (r.away, r.ftag, r.fthg)):
            pts[t] = pts.get(t, 0) + (3 if a_ > b_ else (1 if a_ == b_ else 0)); gf[t] = gf.get(t, 0) + int(a_)
    if pts:
        lid = max(pts, key=lambda t: pts[t]); out["lider"] = (lid, pts[lid])
        at = max(gf, key=lambda t: gf[t]); out["ataque"] = (at, gf[at])
    try:
        ps = db.load_table("player_stats")
        ps = nombres.un_nombre(ps[ps.match_id.isin(set(pl.match_id))])
        out["usados"] = int(ps[ps.minutes.fillna(0) > 0].assign(pid=ps.player_id.fillna(ps.player)).pid.nunique())
        g = ps.assign(pid=ps.player_id.fillna(ps.player)).sort_values("match_id").groupby("pid").agg(player=("player", "last"), v=("totalGoals", "sum"), a_=("goalAssists", "sum"), mn_=("minutes", "sum"))
        g = g.sort_values(["v", "a_", "mn_", "player"], ascending=[False, False, True, True])
        if len(g) and g.v.iloc[0] > 0:
            out["pichichi"] = (_acentos(g.player.iloc[0], g.index[0]), int(g.v.iloc[0]), _pid(g.index[0]))
            out["pichichi_emp"] = int((g.v == g.v.iloc[0]).sum()) - 1   # cuántos más tienen los mismos goles
            out["pichichi_con"] = [(_acentos(g.player.iloc[k], g.index[k]), _pid(g.index[k])) for k in range(1, 1 + out["pichichi_emp"])]
    except Exception:
        pass
    return out


def estadisticas_html(matches: pd.DataFrame) -> str:
    """Todas las estadísticas de la temporada: liga, jugadores (ordenables y filtrables), porteros y equipos."""
    from . import crests
    season = matches[matches.played].season.max()
    pl = matches[matches.played & (matches.season == season)]
    if pl.empty:
        return "<p class='note'>Aún no hay partidos jugados esta temporada.</p>"
    n = len(pl)
    gl = int(pl.fthg.sum() + pl.ftag.sum())
    hw, dd, aw = (pl.fthg > pl.ftag).mean(), (pl.fthg == pl.ftag).mean(), (pl.fthg < pl.ftag).mean()
    cards = (pl[["hy", "ay", "hr", "ar"]].fillna(0).sum(axis=1)).mean()
    o25 = ((pl.fthg + pl.ftag) > 2.5).mean()
    btts = ((pl.fthg > 0) & (pl.ftag > 0)).mean()
    kp = [(f"{n}", "partidos jugados"), (f"{gl}", f"goles · {gl / n:.2f} por partido".replace(".", ",")),
          (pct(hw), f"ganan los locales · empates {pct(dd)} · visitantes {pct(aw)}"), (pct(o25), "partidos con más de 2,5 goles"),
          (pct(btts), "partidos en que marcan los dos"), (f"{cards:.1f}".replace(".", ","), "tarjetas por partido")]
    def num(v, d=0):
        return "–" if v != v else (f"{v:.{d}f}".replace(".", ","))

    def mil(v):      # miles con punto: 1.117
        return f"{int(v or 0):,}".replace(",", ".")
    # jugadores
    ptab = gtab = ""
    try:
        ps = db.load_table("player_stats")
        ps = nombres.un_nombre(ps[ps.match_id.isin(set(pl.match_id))])
        ps["date"] = ps.match_id.map(dict(zip(pl.match_id, pl.date)))
        ps = ps.sort_values("date")
        ps["pj"] = (ps.minutes.fillna(0) > 0).astype(int)
        ps["tit"] = ps.starter.fillna(0).astype(int)
        key = ps.player_id.fillna(ps.player)
        agg = ps.groupby(key).agg(player=("player", "last"), team=("team", "last"), pj=("pj", "sum"), tit=("tit", "sum"), mins=("minutes", "sum"),
                                  g=("totalGoals", "sum"), a=("goalAssists", "sum"), sh=("totalShots", "sum"), st=("shotsOnTarget", "sum"),
                                  y=("yellowCards", "sum"), r=("redCards", "sum"), fc=("foulsCommitted", "sum"), fs=("foulsSuffered", "sum"),
                                  off=("offsides", "sum"))
        agg = agg[agg.pj > 0]
        agg["ga"] = agg.g + agg.a
        cols = [("pj", "PJ"), ("mins", "Min"), ("g", "Goles"), ("a", "Asist."), ("ga", "G+A"), ("sh", "Tiros"), ("st", "A puerta"),
                ("y", "Amarillas"), ("r", "Rojas"), ("fc", "F. com."), ("fs", "F. rec."), ("off", "F. juego")]
        EXTRA, XC = {"ga", "r", "fc", "fs", "off"}, " class='xc'"     # tabla de pizarra: estas salen solo al ordenar por ellas
        largo = {"fc": "Faltas cometidas", "fs": "Faltas recibidas", "off": "Fueras de juego", "ga": "Goles + asistencias", "pj": "Partidos jugados", "mins": "Minutos"}
        rows = []
        for x in agg.sort_values(["g", "a", "mins", "player"], ascending=[False, False, True, True]).itertuples():
            tds = "".join(f"<td data-v='{getattr(x, c) or 0:.0f}'{XC if c in EXTRA else ''}>{mil(getattr(x, c))}</td>" for c, _ in cols)
            rows.append(f"<tr data-team='{e(x.team)}'><td class='rk'></td><td class='l pn'><span class='pn-in'>{crests.img(x.team, 22)}<span class='pn-x'><a class='pl' href='#j/{_pid(x.Index)}'>{e(_acentos(x.player, x.Index))}</a><small>{e(nombres.corto(x.team))}</small></span></span></td>"
                        f"<td class='l tm'>{e(x.team)}</td>{tds}</tr>")
        ths = "".join(f"<th data-k='{i + 3}'{XC if c in EXTRA else ''}{' aria-sort=\"descending\"' if c == 'g' else ''}" + (f" title='{largo[c]}'" if c in largo else "") + f">{lab}</th>" for i, (c, lab) in enumerate(cols))
        teams = sorted(agg.team.unique())
        opts = "<option value=''>Todos los equipos</option>" + "".join(f"<option value='{e(t)}'>{e(nombres.corto(t))}</option>" for t in teams)
        quick = "".join(f"<button type='button' data-q='{[x[0] for x in cols].index(c) + 3}'{' aria-pressed=\"true\"' if c == 'g' else ''}>{lab}</button>"
                        for c, lab in (("g", "Goleadores"), ("a", "Asistentes"), ("ga", "Goles + asist."), ("st", "Tiros a puerta"), ("y", "Amarillas"), ("mins", "Minutos")))
        ptab = f"""<section class="panel st-sec" id="est-jugadores"><h2>Jugadores</h2>
<div class="st-ctl"><div class="st-q">{quick}</div><select class="st-team" aria-label="Filtrar por equipo">{opts}</select></div>
<div class="tblw"><table class="sortt" data-limit="10" data-key="5"><thead><tr><th>#</th><th class="l">Jugador</th><th class="l">Equipo</th>{ths}</tr></thead>
<tbody>{''.join(rows)}</tbody></table></div>
<button type="button" class="st-more">Ver todos</button>
<p class="note"><span class="nt-pc">Pulsa en cualquier columna para ordenar.</span><span class="nt-mv">Elige en el desplegable el dato por el que ordenar.</span> Datos de las actas de cada partido de la temporada.</p></section>"""
        gk = ps[ps.pos.astype(str).str.upper().isin(["G", "GK", "POR"]) & (ps.minutes.fillna(0) > 0)].copy()
        if gk.empty:
            gk = ps[ps.saves.notna() & (ps.minutes.fillna(0) > 0)].copy()
        if not gk.empty:
            gk["cs"] = ((gk.goalsConceded.fillna(0) == 0) & (gk.minutes >= 85)).astype(int)
            k2 = gk.player_id.fillna(gk.player)
            ga = gk.groupby(k2).agg(player=("player", "last"), team=("team", "last"), pj=("pj", "sum"), mins=("minutes", "sum"),
                                    sv=("saves", "sum"), gc=("goalsConceded", "sum"), cs=("cs", "sum"))
            ga = ga[ga.pj >= 2]
            ga["pc"] = ga.sv / (ga.sv + ga.gc).replace(0, np.nan)
            ga["g90"] = ga.gc / ga.mins * 90
            gr = "".join(f"<tr data-team='{e(x.team)}'><td class='rk'></td><td class='l pn'><span class='pn-in'>{crests.img(x.team, 22)}<span class='pn-x'><a class='pl' href='#j/{_pid(x.Index)}'>{e(_acentos(x.player, x.Index))}</a><small>{e(nombres.corto(x.team))}</small></span></span></td><td class='l tm'>{e(x.team)}</td>"
                         f"<td data-v='{x.pj}'>{int(x.pj)}</td><td data-v='{x.sv:.0f}'>{int(x.sv)}</td><td data-v='{x.gc:.0f}'>{int(x.gc)}</td>"
                         f"<td data-v='{-x.g90:.3f}'>{num(x.g90, 2)}</td><td data-v='{(x.pc if x.pc == x.pc else 0):.3f}'>{num(100 * x.pc, 1) + ' %' if x.pc == x.pc else '–'}</td>"
                         f"<td data-v='{x.cs}'>{int(x.cs)}</td></tr>" for x in ga.sort_values("sv", ascending=False).itertuples())
            gtab = f"""<details class="pl-dd"><summary>Ver la tabla completa</summary><div class="pl-in"><div class="tblw"><table class="sortt" data-limit="0" data-key="4"><thead><tr><th>#</th><th class="l">Portero</th><th class="l">Equipo</th>
<th data-k="3">PJ</th><th data-k="4" aria-sort="descending">Paradas</th><th data-k="5">Encajados</th><th data-k="6" title="Ordenar: menos encajados por 90'">Goles / 90'</th>
<th data-k="7">% paradas</th><th data-k="8">Porterías a cero</th></tr></thead><tbody>{gr}</tbody></table></div></div></details>"""
    except Exception:
        pass
    # equipos: «Equipos en cifras» (20/12/2026, boceto A): ranking por cifra a la vista y la tabla completa plegada. 21/12/2026
    # (P10 y P11): ahí entran también la forma (puntos en los últimos cinco partidos) y los puntos remontados y escapados
    from . import equipos_cifras as _ec
    try:
        tbx = db.load_table("team_box")
    except Exception:
        tbx = None
    try:
        _extra = _tx.cifras_extra(matches)
    except Exception as ex:
        print(f"[aviso] forma y remontadas en «Equipos en cifras»: {ex}")
        _extra = None
    ttab = _ec.seccion(pl, tbx, _extra)
    # Estadísticas son las cifras de jugadores y equipos (P10/P11): Jugadores · Equipos en cifras · Porteros (con «Goles evitados» como
    # segunda vista) · Trofeos (el Zamora, el Zarra y la carrera del pichichi) · En forma · Tiros (el mapa y los rematadores, plegados)
    try:
        season_, p_, eqs_ = _tx._temporada(matches)
        ps_ = _tx._ps(p_)
    except Exception as ex:
        print(f"[aviso] estadísticas nuevas: {ex}")
        ps_ = pd.DataFrame()
    from . import forma_records as _fr, porteros as _pt
    por = ""
    if gtab or not ps_.empty:
        muro = _tx.muro_html(matches, ps_) if not ps_.empty else ""
        evi = _pt.bloque_html(matches, cuerpo=True)
        _cuerpo_p = f"{muro}{gtab}"
        if evi:
            por = (f"<section class='panel st-sec' id='est-porteros'><h2>Porteros</h2>"
                   f"<div class='seg-tabs pt-tabs' role='group' aria-label='Vista'><button type='button' data-v='porteros' aria-pressed='true'>Porteros</button>"
                   f"<button type='button' data-v='evitados' aria-pressed='false'>Goles evitados</button></div>"
                   f"<div class='pt-p' data-v='porteros'>{_cuerpo_p}</div><div class='pt-p' data-v='evitados' hidden>{evi}</div>{PT_JS}</section>")
        elif _cuerpo_p.strip():
            por = f"<section class='panel st-sec' id='est-porteros'><h2>Porteros</h2>{_cuerpo_p}</section>"
    car_in = _tx.carrera_html(matches, ps_, cuerpo=True) if not ps_.empty else ""
    tro = _tx.trofeos_html(matches, ps_, carrera=car_in) if not ps_.empty else ""
    if not tro and car_in:   # (Liga F no tiene el Zamora ni el Zarra: la carrera del pichichi va sola)
        tro = _tx.carrera_html(matches, ps_)
    fo = _fr.forma_html(matches)
    mt = ""
    try:   # el mapa de tiros C (17/12/2026; solo Primera, que tiene dónde fue cada tiro) y los rematadores, plegados, en un solo bloque
        from . import mapa_tiros as _mt
        _sea = str(matches[matches.played].season.max())
        mt = _mt.estadisticas_html(_sea, cuerpo=True) if _mt.datos(_sea) else ""
    except Exception as ex:
        print(f"[aviso] mapa de tiros en Estadísticas: {ex}")
    rem = _tx.rematadores_html(matches, ps_, cuerpo=True) if not ps_.empty else ""
    tiros = ""
    if mt or rem:
        tiros = ("<section class='panel st-sec' id='est-tiros'><h2>Tiros</h2>"
                 + (f"<div class='ti-b'><h3>Mapa de tiros</h3>{mt}</div>" if mt else "")
                 + (f"<div class='ti-b'><h3>Los rematadores</h3>{rem}</div>" if rem else "") + "</section>")
    out_st = ptab + ttab + por + tro + fo + tiros
    # B19 (20/12/2026): el índice lleva todos los apartados, en el orden de la página, y se queda fijo al bajar
    _lab = {"jugadores": "Jugadores", "tiros": "Tiros", "carrera": "Carrera del pichichi", "trofeos": "Trofeos", "forma": "En forma",
            "porteros": "Porteros", "equipos": "Equipos"}
    _ids = [i_ for i_ in re.findall(r"<section[^>]*\bid=[\"'](est-[a-z]+)[\"']", out_st) if i_[4:] in _lab]
    _nv = "<nav class='st-nav' aria-label='Apartados de Estadísticas'>" + "".join(f"<a href='#{i_}'>{_lab[i_[4:]]}</a>" for i_ in _ids) + "</nav>"
    return _nv + out_st + (ST_NAV_JS if len(_ids) > 1 else "")


PT_JS = """<script>(() => {   // Porteros · Goles evitados: dos vistas del mismo bloque (21/12/2026)
  const sec = document.getElementById("est-porteros"); if (!sec || sec.dataset.js) return; sec.dataset.js = "1";
  const bs = [...sec.querySelectorAll(".pt-tabs button")], ps = [...sec.querySelectorAll(":scope > .pt-p")];
  bs.forEach(b => b.addEventListener("click", () => { bs.forEach(x => x.setAttribute("aria-pressed", String(x === b))); ps.forEach(p => { p.hidden = p.dataset.v !== b.dataset.v; }); }));
})();</script>"""


ST_NAV_JS = """<script>(() => {   // el apartado que se lee se marca en el índice fijo (B19, 20/12/2026; también en Temporada, 21/12/2026)
  const nav = [...document.querySelectorAll(".st-nav")].find(n => !n.dataset.js); if (!nav) return; nav.dataset.js = "1";
  const as = [...nav.querySelectorAll("a")], secs = as.map(a => document.getElementById(a.getAttribute("href").slice(1)));
  const quieto = matchMedia("(prefers-reduced-motion: reduce)"); let act = -1, raf = 0;
  const marca = i => { if (i === act) return; act = i; as.forEach((a, k) => { a.classList.toggle("on", k === i); if (k === i) a.setAttribute("aria-current", "true"); else a.removeAttribute("aria-current"); });
    const b = as[i]; if (b && nav.scrollWidth > nav.clientWidth) nav.scrollTo({left: b.offsetLeft - (nav.clientWidth - b.offsetWidth) / 2, behavior: quieto.matches ? "auto" : "smooth"}); };
  const v = nav.closest(".view");
  const lee = s => { if (!v || v.hidden) return -1;
    const fi = window.LabIr && window.LabIr.fijo(), kf = fi ? secs.indexOf(fi) : -1; if (kf >= 0) return kf;
    const base = nav.getBoundingClientRect().bottom + 24; let k = 0; secs.forEach((el, i) => { if (el && el.getBoundingClientRect().top <= base) k = i; });
    const fin = s ? s.vh + s.y >= s.alto - 4 : innerHeight + scrollY >= document.documentElement.scrollHeight - 4;
    return fin ? as.length - 1 : k; };
  const pinta = k => { if (k >= 0) marca(k); };
  const calcula = () => { raf = 0; pinta(lee()); };
  const pide = () => { if (!raf) raf = requestAnimationFrame(calcula); };
  (window.__labSc = window.__labSc || []).push({lee, pinta}); addEventListener("hashchange", () => setTimeout(pide, 120)); document.addEventListener("click", () => setTimeout(pide, 150));
  nav.addEventListener("click", ev => { const a = ev.target.closest("a"), k = as.indexOf(a), el = secs[k];
    if (!el || !window.LabIr || ev.ctrlKey || ev.metaKey || ev.shiftKey) return;
    ev.preventDefault(); marca(k); window.LabIr(el, {resta: () => nav.offsetHeight}); });
  pide();
})();</script>"""


def _evo_css() -> str:
    from . import evolucion
    return evolucion.CSS


def _evo_js() -> str:
    from . import evolucion
    return evolucion.JS


CPA_IDS: set = set()   # lleva página «Cómo puede acabar la liga» con la evolución (la monta build_report)


def cpl_html(sim: pd.DataFrame) -> str:
    """«Cómo puede acabar la liga»: las barras de puntos (opción A del 9/12/2026). Van en Temporada y en su página
    con la evolución (c6, 18/12/2026)."""
    from . import crests
    if sim is not None and not sim.empty:
        S = sim.sort_values("puntos_esperados", ascending=False)
        # opción A de los bocetos del 9/12/2026: cada equipo, una barra con lo que tiene (oscuro) y lo que sumaría de media
        # (rayado), y etiquetas solo con lo que se juega
        top_lab = "Asciende" if config.SEGUNDA else "Top 4"
        tope = max(10, int(np.ceil(float(S.puntos_esperados.max()) / 10.0)) * 10)
        def pc_(v):
            return "más del 99 %" if v >= 0.995 else ("menos del 1 %" if v < 0.01 else f"{100 * v:.0f} %")
        # B16 (20/12/2026): nada de «menos del 1 %»: solo se etiqueta lo que se juega el equipo
        def chips(r):
            c, t4, de = float(r.campeon), float(r.zona1), float(r.descenso)
            out_ = ""
            if c >= 0.01:
                out_ += f"<span class='ch c'>Campeón {pc_(c)}</span>"
            if t4 >= 0.01 and (c < 0.01 or config.SEGUNDA):     # en Segunda, el ascenso importa aunque pueda ser campeón
                out_ += f"<span class='ch t'>{top_lab} {pc_(t4)}</span>"
            if config.SEGUNDA and "zona2" in S.columns:   # P9 (21/12/2026): jugar el playoff de ascenso (del 3.º al 6.º), con los mismos cálculos
                po = max(0.0, float(r.zona2) - t4)
                if po >= 0.01:
                    out_ += f"<span class='ch p'>Playoff {pc_(po)}</span>"
            if de >= 0.01:
                out_ += f"<span class='ch d'>Desciende {pc_(de)}</span>"
            return out_
        rows = ""
        try:     # P9: debajo del nombre, lo que le falta (o le sobra) frente a las zonas de la tabla
            dist = _tx.distancias_liga(MATCHES_REF["m"]) if MATCHES_REF.get("m") is not None else {}
        except Exception as ex:
            print(f"[aviso] distancias a las zonas: {ex}")
            dist = {}
        for i, r in enumerate(S.itertuples(), 1):
            a_ = 100 * float(r.puntos_actuales) / tope
            f_ = 100 * float(r.puntos_esperados) / tope
            _d = dist.get(r.equipo)
            rows += (f"<div class='cpl' title='{e(r.equipo)}: {int(r.puntos_actuales)} puntos ahora; {r.puntos_esperados:.0f} al final, de media'>"
                     f"<span class='n'>{i}</span>{crests.img(r.equipo, 20)}<span class='cpn'><b>{e(nombres.corto(r.equipo))}</b>"
                     + (f"<small class='cpd'>{e(_d)}</small>" if _d else "") + "</span>"
                     f"<span class='cpb'><i class='a' style='width:{a_:.1f}%'></i><i class='f' style='left:{a_:.1f}%;width:{max(0.0, f_ - a_):.1f}%'></i>"
                     f"<em style='left:{f_:.1f}%'>{r.puntos_esperados:.0f}</em></span><span class='chs'>{chips(r)}</span></div>")
        # C31 (20/12/2026): debajo del título, hasta qué día llegan las cifras. 21/12/2026: antes decía «Tras la jornada 16» y las barras
        # usaban los puntos de hoy (la 17 a medias y partidos adelantados); ahora dice lo que enseña
        tras_ = ""
        try:
            mm_ = MATCHES_REF.get("m")
            if mm_ is not None:
                x_ = mm_[mm_.season == mm_[mm_.played].season.max()]
                ult_ = pd.to_datetime(x_[x_.played.astype(bool)].date).max()
                if pd.notna(ult_):
                    tras_ = f"<p class='cpl-tras'>Con lo jugado hasta el {ult_.day} de {_MESES_L[ult_.month]}</p>"
        except Exception:
            tras_ = ""
        return (f"""<section><div class="sub-h"><h2>Cómo puede acabar la liga</h2></div>{tras_}
<p class="lead2"><span class="cpl-larga">Cada barra va de 0 a {tope} puntos: lo oscuro es lo que tiene cada equipo y lo rayado, lo que sumaría de media en lo que
queda; la cifra son los puntos al final. Las etiquetas dicen qué opciones tiene de ser campeón, de {"lograr una de las dos plazas de ascenso directo (los filiales no pueden subir, así que su plaza pasa al siguiente), de jugar el playoff de ascenso" if config.SEGUNDA else "quedar entre los cuatro primeros"} o de descender, y solo salen cuando hay algo en juego. Debajo de cada nombre, lo que le falta frente a las zonas de la tabla.</span><span class="cpl-corta">Cada barra va de 0 a {tope} puntos: lo oscuro, lo que tiene cada equipo; lo rayado, lo que sumaría de media; la cifra, los puntos al final.</span></p>
<div class="box cpls"><div class="cpl-k"><span><i class="k1"></i>Puntos ahora</span><span><i class="k2"></i>Lo que sumaría</span></div>{rows}</div></section>""")
    return ""


def _jornadas_cerradas(ms: pd.DataFrame) -> list[int]:
    """Jornadas cerradas de la temporada: más de la mitad jugada y ningún partido por jugar, salvo los aplazados (los que se
    jugarían más de dos días después del último jugado). Sin pedir la crónica de cada partido: así entran también las primeras."""
    md_ = pd.to_numeric(ms.matchday, errors="coerce")
    out = []
    for md in sorted(int(x) for x in md_.dropna().unique()):
        g = ms[md_ == md]
        jug = g[g.played.astype(bool)]
        if not len(jug) or 2 * len(jug) <= len(g):
            continue
        pend = g[~g.played.astype(bool)]
        if len(pend) and (pd.to_datetime(pend.date) <= pd.to_datetime(jug.date).max() + pd.Timedelta(days=2)).any():
            continue
        out.append(md)
    return out


def _carta_cifras(ms: pd.DataFrame, md: int, eqs) -> str:
    """Una jornada cerrada sin resumen escrito: sus cifras (en la cabecera) y su resultado más abultado, sin historias."""
    from . import crests, jornada_resumen
    g = ms[ms.played.astype(bool) & (pd.to_numeric(ms.matchday, errors="coerce") == md)].copy()
    if g.empty:
        return ""
    g["_d"] = (g.fthg - g.ftag).abs(); g["_t"] = g.fthg + g.ftag
    x = g.sort_values(["_d", "_t", "date"], ascending=[False, False, True]).iloc[0]
    h, a_, g1, g2 = x.home, x.away, int(x.fthg), int(x.ftag)
    cab = "El resultado más abultado" if x["_d"] else "El partido con más goles"
    txt = jornada_resumen.resalta(f"{e(nombres.corto(h))} {g1}-{g2} {e(nombres.corto(a_))}", eqs)
    return (f"<div class='j5-s' tabindex='0'><div class='j5k'><span class='j5k-t'><span class='j5k-c'>{crests.img(h, 34)}{crests.img(a_, 34)}</span></span>"
            f"<b class='j5k-d'>{g1}<i>-</i>{g2}</b><p>{cab}: {txt}.</p></div></div>")


def asi_fue_cada_jornada_html(matches: pd.DataFrame) -> str:
    """«Así fue cada jornada» (Temporada): el archivo de todas las jornadas cerradas, de la 1 a la última, y cada una lleva a la suya
    (21/12/2026, P6). Con resumen escrito (`data/[segunda/]jornadas/`, algunos con «archivo»), el de siempre: cifras e historias. Sin
    él, una tarjeta con las cifras de la jornada y su resultado más abultado. Las seis últimas, a la vista; el resto, en el desplegable
    de siempre y con un selector de jornada (una a una, que apiladas el bloque se haría eterno en el móvil)."""
    from . import jornada_resumen
    season = matches[matches.played].season.max()
    ms = matches[matches.season == season]
    eqs = sorted(set(ms.home))
    items = []     # (jornada, html), de la más reciente a la más antigua
    for md in reversed(_jornadas_cerradas(ms)):
        J = jornada_resumen.cargar(md, matches)
        if J and jornada_resumen.publico(J):
            h = j5_html(J, matches, f"Jornada {md}", sin_sub=True)
        else:
            c = _carta_cifras(ms, md, eqs)
            h = j5_html(None, matches, f"Jornada {md}", extra=c, md=md, sin_sub=True) if c else ""
        if h:
            h = h.replace("</article>", f"<a class='q-lnk j5-ir' href='#jornada-{md}'>Ver la jornada <i class='fl'>→</i></a></article>")
            items.append((md, h))
    if not items:
        return ""
    items = sorted(items)   # de la jornada 1 a la última; sale la última, y las demás con su botón (21/12/2026)
    ult = items[-1][0]
    btn = "".join(f"<button type='button' data-j='{md}' aria-pressed='{'true' if md == ult else 'false'}'>J{md}</button>" for md, _ in items)
    cuerpo = "".join(f"<div class='j5-it' data-j='{md}'{'' if md == ult else ' hidden'}>{h}</div>" for md, h in items)
    return ("<section id=\"t-jornadas\"><div class=\"sub-h\"><h2>Resúmenes de la jornada</h2></div>"
            f"<div class='seg-tabs j5-tabs' role='group' aria-label='Elegir jornada'>{btn}</div>{cuerpo}{J5_SEL_JS}</section>")


J5_SEL_JS = """<script>(() => {   // «Resúmenes de la jornada» de Temporada: una jornada cada vez, con una fila de botones (21/12/2026)
  const sec = document.getElementById("t-jornadas"); if (!sec || sec.dataset.js) return; sec.dataset.js = "1";
  const fila = sec.querySelector(".j5-tabs"), bs = [...fila.querySelectorAll("button")], its = [...sec.querySelectorAll(".j5-it")];
  const quieto = matchMedia("(prefers-reduced-motion: reduce)");
  const centra = b => { if (fila.scrollWidth > fila.clientWidth) fila.scrollTo({left: b.offsetLeft - (fila.clientWidth - b.offsetWidth) / 2, behavior: quieto.matches ? "auto" : "smooth"}); };
  const ver = (v, anima) => { bs.forEach(x => x.setAttribute("aria-pressed", String(x.dataset.j === v))); its.forEach(x => { x.hidden = x.dataset.j !== v; });
    const b = bs.find(x => x.dataset.j === v); if (b) { if (anima) centra(b); else fila.scrollLeft = Math.max(0, b.offsetLeft - (fila.clientWidth - b.offsetWidth) / 2); } };
  bs.forEach(b => b.addEventListener("click", () => ver(b.dataset.j, true)));
  const ini = bs.find(x => x.getAttribute("aria-pressed") === "true"); if (ini) { ver(ini.dataset.j, false); new IntersectionObserver((es, o) => { if (es[0].isIntersecting) { const on = bs.find(x => x.getAttribute("aria-pressed") === "true"); if (on) fila.scrollLeft = Math.max(0, on.offsetLeft - (fila.clientWidth - on.offsetWidth) / 2); o.disconnect(); } }).observe(fila); }
})();</script>"""


def temporada_html(matches: pd.DataFrame, sim: pd.DataFrame) -> str:
    """Temporada es la competición (21/12/2026, P8 a P11): cómo puede acabar la liga, el calendario que queda, la liga jornada a
    jornada (puntos y puestos), los récords de la temporada y el archivo de todas las jornadas. Las cifras de equipos y jugadores
    (goles y forma, puntos remontados, porteros, trofeos…) están en Estadísticas."""
    from . import crests
    season = matches[matches.played].season.max()
    p = matches[matches.played & (matches.season == season)].copy()
    p["md"] = pd.to_numeric(p.matchday, errors="coerce")
    out = []
    out_cal = out_liga = _rec = ""
    # 1. proyección (y, debajo, el paso a su página con la evolución jornada a jornada: c6, 18/12/2026). P9 (21/12/2026): en Segunda
    # lleva también lo que era «La pelea por subir» (lo que le falta a cada uno) y la probabilidad de jugar el playoff
    _c = cpl_html(sim)
    _acaba = ""
    if _c:
        _acaba = (_c.replace("</section>", "<a class='cpa-go' href='#como-acaba'>Cómo ha cambiado, jornada a jornada →</a></section>", 1)
                  if "como-acaba" in CPA_IDS else _c).replace("<section>", "<section id='t-acaba'>", 1)
    try:      # el calendario que le queda a cada equipo, plegado (equipo_extra.py, 20/12/2026)
        from . import equipo_extra as _ee
        out_cal = _ee.tabla_calendario_html(matches).replace("<section>", "<section id='t-calendario'>", 1)
    except Exception as ex:
        print(f"[aviso] calendario que queda: {ex}")
    # 2. P8 (21/12/2026): «La carrera por arriba» y «La tabla en el tiempo» en un solo bloque con dos vistas
    carrera = ""
    if not p.empty:
        pts = {}
        for r in p.sort_values("date").itertuples():
            for t, gf, ga in ((r.home, r.fthg, r.ftag), (r.away, r.ftag, r.fthg)):
                pts.setdefault(t, []).append(3 if gf > ga else (1 if gf == ga else 0))
        tot = {t: sum(v) for t, v in pts.items()}
        dg_ = {}; gf_ = {}
        for r in p.itertuples():
            for t, a_, b_ in ((r.home, r.fthg, r.ftag), (r.away, r.ftag, r.fthg)):
                dg_[t] = dg_.get(t, 0) + a_ - b_; gf_[t] = gf_.get(t, 0) + a_
        top = sorted(tot, key=lambda t: (-tot[t], -dg_.get(t, 0), -gf_.get(t, 0), t))[:6]
        n = max(len(v) for v in pts.values())
        series = {t: [(i, float(sum(pts[t][:i + 1]))) for i in range(len(pts[t]))] for t in top}
        # B13 (20/12/2026): a la vista, quién va primero y cuánto saca
        _lk = lambda t_: f"<a class='tx-a' href='#{crests.tslug(t_)}'>{e(nombres.corto(t_))}</a>"
        if len(top) > 1:
            _d = tot[top[0]] - tot[top[1]]
            _pre = lambda t_, f_: f_(t_)[:-len(nombres.corto(t_))]   # el artículo, sin el nombre: «el », «la », «del », «de la »
            _lka = lambda t_, f_: f"{_pre(t_, f_)}{_lk(t_)}"
            _res_carrera = (f"{_lka(top[0], nombres.el)}, {nombres.letra9(f'{_d} punto' + ('' if _d == 1 else 's'))} por delante {_lka(top[1], nombres.del_)}" if _d else
                            f"{_lka(top[0], nombres.el)} y {_lka(top[1], nombres.el)}, empatados a {nombres.letra9(f'{tot[top[0]]} puntos')}")
            _res_carrera = _res_carrera[:1].upper() + _res_carrera[1:]   # «El Barça, ocho puntos…» (empieza frase)
        else:
            _res_carrera = ""
        cols = {t: CAT[i] for i, t in enumerate(top)}   # paleta validada, en orden fijo (dos clubes de blanco no pueden compartir color)
        carrera = _pleg("Ver la carrera por arriba", f"<p class='lead2'>Puntos acumulados jornada a jornada de los seis primeros.</p><div class='lc-d'>{line_svg(series, [f'J{i + 1}' for i in range(n)], '', 330, cols, zero=False, escudos=True, w=1000)}</div><div class='lc-m'>{line_svg(series, [f'J{i + 1}' for i in range(n)], '', 380, cols, zero=False, w=400)}</div>", _res_carrera)
    puestos = _tx.tabla_tiempo_html(matches, cuerpo=True)
    if carrera or puestos:
        vistas = [(k, tit, h) for k, tit, h in (("puntos", "Puntos", carrera), ("puestos", "Puestos", puestos)) if h]
        tabs = ("<div class='seg-tabs lj-tabs' role='group' aria-label='Vista'>" if len(vistas) > 1 else "") + (
            "".join(f"<button type='button' data-v='{k}' aria-pressed='{'true' if i == 0 else 'false'}'>{tit}</button>" for i, (k, tit, _) in enumerate(vistas))
            if len(vistas) > 1 else "") + ("</div>" if len(vistas) > 1 else "")
        panes = "".join(f"<div class='lj-p' data-v='{k}'{'' if i == 0 else ' hidden'}>{h}</div>" for i, (k, _, h) in enumerate(vistas))
        out_liga = (f"""<section id="t-liga"><div class="sub-h"><h2>La liga jornada a jornada</h2></div>
{tabs}{panes}{LJ_JS if len(vistas) > 1 else ''}</section>""")
    # 3. los récords de la temporada (21/12/2026: pasan de Estadísticas a Temporada)
    try:
        from . import forma_records as _fr
        _rec = _fr.records_html(matches, temporada=True)
    except Exception as ex:
        print(f"[aviso] récords de la temporada: {ex}")
    # orden nuevo (21/12/2026): cómo puede acabar · récords · resúmenes · calendario · la liga jornada a jornada, con índice fijo arriba
    partes = [h for h in (_acaba, _rec, asi_fue_cada_jornada_html(matches), out_cal, out_liga) if h]
    _lab = {"t-acaba": "Cómo puede acabar", "t-records": "Récords", "t-jornadas": "Resúmenes", "t-calendario": "Calendario", "t-liga": "Jornada a jornada"}
    _ids = [i_ for h in partes for i_ in re.findall(r"<section[^>]*\bid=[\"'](t-[a-z]+)[\"']", h) if i_ in _lab]
    _nv = ("<nav class='st-nav' aria-label='Apartados de Temporada'>" + "".join(f"<a href='#{i_}'>{_lab[i_]}</a>" for i_ in _ids) + "</nav>") if len(_ids) > 1 else ""
    return _nv + "".join(partes) + (ST_NAV_JS if len(_ids) > 1 else "")


LJ_JS = """<script>(() => {   // «La liga jornada a jornada» (Temporada): dos vistas; el desplegable abierto pasa de una a otra (21/12/2026)
  const sec = document.getElementById("t-liga"); if (!sec || sec.dataset.js) return; sec.dataset.js = "1";
  const bs = [...sec.querySelectorAll(".lj-tabs button")], ps = [...sec.querySelectorAll(".lj-p")];
  bs.forEach(b => b.addEventListener("click", () => {
    const antes = ps.find(p => !p.hidden), abierto = !!(antes && antes.querySelector("details.pl-dd[open]"));
    bs.forEach(x => x.setAttribute("aria-pressed", String(x === b))); ps.forEach(p => { p.hidden = p.dataset.v !== b.dataset.v; });
    const d = ps.find(p => !p.hidden).querySelector("details.pl-dd"); if (d && abierto && !d.open) d.open = true;
  }));
})();</script>"""


def team_facts(team: str, before, venue: str = "") -> list[str]:
    """Datos de racha del equipo antes del partido, en frases cortas (los más llamativos primero)."""
    m = MATCHES_REF.get("m")
    if m is None:
        return []
    g = m[m.played & ((m.home == team) | (m.away == team)) & (m.date < pd.Timestamp(before))].sort_values("date")
    if g.empty:
        return []
    seq = []
    for x in g.itertuples():
        gf, ga = (x.fthg, x.ftag) if x.home == team else (x.ftag, x.fthg)
        seq.append((gf, ga, x.home == team, x.season))
    def run(cond, s_=seq):
        n = 0
        for t in reversed(s_):
            if not cond(t):
                break
            n += 1
        return n
    facts = []
    # 13/12/2026: si la racha viene de la temporada pasada, se dice (el Málaga «19 sin ganar» aquí y 16 en Rachas)
    _pasada = lambda n: " contando la temporada pasada" if 0 < n <= len(seq) and seq[-n][3] != seq[-1][3] else ""
    # 21/12/2026: «Encadena siete victorias seguidas» y «Lleva siete partidos sin perder» era el mismo hecho dicho dos veces: si las
    # dos rachas son los mismos partidos, sale solo la más fuerte (la de victorias o la de derrotas)
    c = run(lambda t: t[0] >= t[1])
    cw = run(lambda t: t[0] > t[1])
    if c >= 3 and not (cw >= 3 and cw == c):
        facts.append((c, f"Lleva {c} partidos sin perder{_pasada(c)}"))
    if cw >= 3:
        facts.append((cw + 1, f"Encadena {cw} victorias seguidas{_pasada(cw)}"))
    c = run(lambda t: t[0] <= t[1])
    cl = run(lambda t: t[0] < t[1])
    if c >= 3 and not (cl >= 3 and cl == c):
        facts.append((c, f"Lleva {c} partidos sin ganar{_pasada(c)}"))
    if cl >= 3:
        facts.append((cl + 1, f"Viene de {cl} derrotas seguidas{_pasada(cl)}"))
    c = run(lambda t: t[0] > 0)
    if c >= 4:
        facts.append((c - 1, f"Ha marcado en sus últimos {c} partidos{_pasada(c)}"))
    c = run(lambda t: t[0] == 0)
    if c >= 2:
        facts.append((c + 1, f"No marca desde hace {c} partidos{_pasada(c)}"))
    c = run(lambda t: t[1] > 0)
    if c >= 5:
        facts.append((c - 2, f"Ha encajado en los últimos {c} partidos{_pasada(c)}"))
    c = run(lambda t: t[1] == 0)
    if c >= 2:
        facts.append((c + 1, f"Lleva {c} partidos seguidos sin encajar{_pasada(c)}"))
    cur = seq[-1][3]
    if venue in ("home", "away"):
        vs = [t for t in seq if t[3] == cur and t[2] == (venue == "home")]
        if len(vs) >= 3:
            w = sum(t[0] > t[1] for t in vs); d_ = sum(t[0] == t[1] for t in vs); l_ = sum(t[0] < t[1] for t in vs)
            pl = lambda n, a, b: f"{n} {a if n == 1 else b}"
            partes = [pl(n_, a_, b_) for n_, a_, b_ in ((w, "victoria", "victorias"), (d_, "empate", "empates"), (l_, "derrota", "derrotas")) if n_]
            facts.append((1.5, f"{'En casa' if venue == 'home' else 'Fuera'} esta temporada: "    # sin «0 empates» (18/12/2026)
                               + (", ".join(partes[:-1]) + " y " + partes[-1] if len(partes) > 1 else partes[0])))
    last5 = seq[-5:]
    gf5, ga5 = sum(t[0] for t in last5), sum(t[1] for t in last5)
    facts.append((1, f"Últimos 5 partidos: {int(gf5)} goles a favor y {int(ga5)} en contra"))
    lx = g.iloc[-1]
    gf_, ga_ = (lx.fthg, lx.ftag) if lx.home == team else (lx.ftag, lx.fthg)
    rival = lx.away if lx.home == team else lx.home
    verb = "Ganó" if gf_ > ga_ else ("Empató" if gf_ == ga_ else "Perdió")
    facts.append((2.2, f"{verb} {int(gf_)}-{int(ga_)} {nombres.al(rival) if gf_ > ga_ else 'con ' + nombres.el(rival) if gf_ == ga_ else 'ante ' + nombres.el(rival)} en su último partido"))
    try:
        ps = db.load_table("player_stats")
        ids = set(m[(m.season == cur) & m.played & ((m.home == team) | (m.away == team)) & (m.date < pd.Timestamp(before))].match_id)
        from . import fichajes as _fc
        suyos = nombres.un_nombre(ps[ps.match_id.isin(ids) & (ps.team == team)])
        gs = suyos[~suyos.player.isin(nombres.unificados(team, _fc.se_fue(team)))].groupby("player").totalGoals.sum().sort_values(ascending=False)
        if len(gs) and gs.iloc[0] >= 2:
            facts.append((2.1, f"Su máximo goleador: {gs.index[0]}, con {int(gs.iloc[0])} goles"))
    except Exception:
        pass
    # del uno al nueve en letra (20/12/2026), salvo en el marcador del último partido («Ganó 2-1 …»)
    return [f if f.startswith(("Ganó ", "Empató ", "Perdió ")) else nombres.letra9(f) for _, f in sorted(facts, key=lambda x: -x[0])[:5]]


def _fact(x: str, team: str) -> str:
    """Un dato de «Cómo llegan», con el nombre del goleador enlazado a su ficha."""
    k = "Su máximo goleador: "
    if x.startswith(k) and ", con " in x:
        quien, resto = x[len(k):].rsplit(", con ", 1)
        return f"{k}{jl(quien, team)}, con {e(resto)}"
    return e(x)


def facts_html(home: str, away: str, before) -> str:
    from . import crests
    H, A = team_facts(home, before, "home"), team_facts(away, before, "away")
    if not H and not A:
        return ""
    m = MATCHES_REF.get("m")
    hh = m[m.played & (m.date < pd.Timestamp(before)) & (((m.home == home) & (m.away == away)) | ((m.home == away) & (m.away == home)))].sort_values("date").tail(5)
    if len(hh) >= 2:
        wh = sum(1 for x in hh.itertuples() if (x.fthg > x.ftag and x.home == home) or (x.ftag > x.fthg and x.away == home))
        wa = sum(1 for x in hh.itertuples() if (x.fthg > x.ftag and x.home == away) or (x.ftag > x.fthg and x.away == away))
        v = lambda n: f"{n} victoria" if n == 1 else f"{n} victorias"
        H.append(nombres.letra9(f"Contra el {away}: {v(wh)} en los últimos {len(hh)} enfrentamientos"))
        A.append(nombres.letra9(f"Contra el {home}: {v(wa)} en los últimos {len(hh)} enfrentamientos"))
    col = lambda t, L: (f"<div><h4>{crests.img(t, 20)}{e(t)}</h4><ul>" + "".join(f"<li>{_fact(x, t)}</li>" for x in L) + "</ul></div>")
    return f"<div class='panel facts2'><h3>Lo que hay que saber</h3><div class='f2'>{col(home, H)}{col(away, A)}</div></div>"


ICO_CASA = ('<svg class="ico" viewBox="0 0 16 16" aria-label="en casa" role="img"><path d="M2 7.5 8 2.5l6 5V14H10v-4H6v4H2z" '
            'fill="currentColor"/></svg>')
ICO_AVION = ('<svg class="ico" viewBox="0 0 16 16" aria-label="fuera" role="img"><path d="M15 8.6v-1.3L9.4 4.2V1.6C9.4.9 8.8.4 8 .4s-1.4.5-1.4 1.2v2.6'
             'L1 7.3v1.3l5.6-1.6v3.5L5 11.6v1.1l3-.8 3 .8v-1.1l-1.6-1.1V7z" fill="currentColor"/></svg>')


def _tablas(before) -> dict:
    """Clasificación general, en casa y fuera de la temporada en curso antes de una fecha."""
    m = MATCHES_REF.get("m")
    key = ("tablas", str(pd.Timestamp(before).normalize()))
    if key in MATCHES_REF:
        return MATCHES_REF[key]
    if m is None:
        return {}
    kn = pd.Timestamp(before)
    kn = (kn.tz_convert("Europe/Madrid").tz_localize(None) if kn.tzinfo else kn).normalize()
    season = m[m.date <= kn].season.max()
    p = m[m.played & (m.season == season) & (m.date < kn)]
    teams = sorted(set(m[m.season == season].home) | set(m[m.season == season].away))
    out = {}
    for k in ("general", "casa", "fuera"):
        st = {t: {"pj": 0, "g": 0, "e": 0, "p": 0, "gf": 0, "gc": 0, "pts": 0} for t in teams}
        for r in p.itertuples():
            for t, gf, ga, es_casa in ((r.home, r.fthg, r.ftag, True), (r.away, r.ftag, r.fthg, False)):
                if (k == "casa" and not es_casa) or (k == "fuera" and es_casa):
                    continue
                d = st[t]; d["pj"] += 1; d["gf"] += int(gf); d["gc"] += int(ga)
                if gf > ga: d["g"] += 1; d["pts"] += 3
                elif gf == ga: d["e"] += 1; d["pts"] += 1
                else: d["p"] += 1
        order = sorted(teams, key=lambda t: (-st[t]["pts"], -(st[t]["gf"] - st[t]["gc"]), -st[t]["gf"], t))
        out[k] = [{"t": t, "pos": i + 1, **st[t]} for i, t in enumerate(order)]
    MATCHES_REF[key] = out
    return out


def _pos(T: dict, k: str, team: str) -> dict | None:
    return next((x for x in T.get(k, []) if x["t"] == team), None)


def estado_frases(team: str, T: dict, venue: str) -> list[str]:
    """Rasgos del equipo en frases cortas: cómo le va en casa, fuera, si empata mucho... (los más claros primero)."""
    g, c, f = _pos(T, "general", team), _pos(T, "casa", team), _pos(T, "fuera", team)
    if not g or g["pj"] < 3:
        return []
    out = []
    pl = lambda n, a, b: f"{n} {a if n == 1 else b}"
    n = len(T["general"])
    # 21/12/2026: cada equipo, lo suyo: el local, su registro en casa; el visitante, el de fuera (antes el local contaba sus salidas)
    if c and c["pj"] >= 3 and venue != "away":
        if c["p"] == 0:
            v_e = " y ".join(pl(n_, a_, b_) for n_, a_, b_ in ((c['g'], 'victoria', 'victorias'), (c['e'], 'empate', 'empates')) if n_)
            out.append((3 if venue == "home" else 1, f"Invicto en casa: {v_e} en {c['pj']} partidos"))
        elif c["g"] / c["pj"] >= 0.6:
            out.append((2.5 if venue == "home" else 1, f"Gana {c['g']} de {c['pj']} en casa"))
        elif c["g"] <= 1 and c["pj"] >= 4:
            out.append((2.5 if venue == "home" else 1, (f"Sin ganar en casa en {c['pj']} partidos" if c['g'] == 0 else f"Solo una victoria en {c['pj']} partidos en casa")))
        # (20/12/2026, C6: el puesto en casa ya está en su casilla; una viñeta que repite una casilla del bloque no sale)
    if f and f["pj"] >= 3 and venue != "home":
        if f["g"] == 0:
            out.append((3 if venue == "away" else 1, f"No ha ganado fuera: {pl(f['e'], 'empate', 'empates')} y {pl(f['p'], 'derrota', 'derrotas')} en {f['pj']} partidos"))
        elif f["p"] == 0:
            v_e = " y ".join(pl(n_, a_, b_) for n_, a_, b_ in ((f['g'], 'victoria', 'victorias'), (f['e'], 'empate', 'empates')) if n_)
            out.append((3 if venue == "away" else 1, f"No ha perdido fuera: {v_e} en {f['pj']} partidos"))
        elif f["g"] / f["pj"] <= 0.2:
            out.append((2.5 if venue == "away" else 1, f"{pl(f['g'], 'victoria', 'victorias')} en {f['pj']} salidas"))
        elif f["g"] / f["pj"] >= 0.5:
            out.append((2.5 if venue == "away" else 1, f"Gana {f['g']} de {f['pj']} fuera"))
        # (idem con el puesto fuera y con los empates: «Empates: 6 de 16» ya es una casilla del bloque)
    gpp = (g["gf"] + g["gc"]) / g["pj"]
    gtx = f"{gpp:.1f}".replace(".", ",").removesuffix(",0")   # «2», no «2,0»
    if gpp >= 3.1:
        out.append((1.4, f"Sus partidos dan {gtx} goles de media"))
    elif gpp <= 2.0:
        out.append((1.4, f"Sus partidos dan solo {gtx} goles de media"))
    letra = lambda t: (lambda u: u[:1].upper() + u[1:])(nombres.letra9(t))     # del uno al nueve en letra (20/12/2026) y con mayúscula inicial
    return [letra(t) for _, t in sorted(out, key=lambda x: -x[0])[:4]]


def _ultimos_todas(team: str, before, n: int = 6) -> list[dict]:
    """Últimos partidos en todas las competiciones (liga de nuestra base; Copa y Europa de ESPN)."""
    m = MATCHES_REF.get("m")
    kn = pd.Timestamp(before)
    kn = (kn.tz_convert("Europe/Madrid").tz_localize(None) if kn.tzinfo else kn).normalize()
    rows = []
    if m is not None:
        season = m[m.date <= kn].season.max()
        for r in m[m.played & (m.season == season) & (m.date < kn) & ((m.home == team) | (m.away == team))].itertuples():
            casa = r.home == team
            rows.append({"date": pd.Timestamp(r.date), "comp": "Liga", "home": casa, "rival": r.away if casa else r.home,
                         "gf": int(r.fthg if casa else r.ftag), "ga": int(r.ftag if casa else r.fthg), "pf": None, "pa": None})
    try:
        from . import todas
        x = todas.partidos(team)
        for r in x[(x.comp != "Liga") & (x.date < kn)].itertuples():
            pf = None if r.pf is None or r.pf != r.pf else int(r.pf)
            pa = None if r.pa is None or r.pa != r.pa else int(r.pa)
            rows.append({"date": r.date.normalize(), "comp": r.comp, "home": bool(r.home), "rival": r.rival, "gf": r.gf, "ga": r.ga, "pf": pf, "pa": pa})
    except Exception:
        pass
    return sorted(rows, key=lambda x: x["date"], reverse=True)[:n]


def _liga_partidos(team: str, before) -> list[dict]:
    """Los partidos de liga de la temporada antes de la fecha (los mismos que cuentan en `_tablas`), del más reciente al
    más antiguo, con el resultado para el equipo y el marcador como fue."""
    m = MATCHES_REF.get("m")
    if m is None:
        return []
    kn = pd.Timestamp(before)
    kn = (kn.tz_convert("Europe/Madrid").tz_localize(None) if kn.tzinfo else kn).normalize()
    season = m[m.date <= kn].season.max()
    p = m[m.played & (m.season == season) & (m.date < kn) & ((m.home == team) | (m.away == team))]
    out = []
    for r in p.sort_values("date", ascending=False).itertuples():
        casa = r.home == team
        gf, ga = (int(r.fthg), int(r.ftag)) if casa else (int(r.ftag), int(r.fthg))
        out.append({"mid": r.match_id, "date": pd.Timestamp(r.date), "home": casa, "rival": r.away if casa else r.home,
                    "hg": int(r.fthg), "ag": int(r.ftag), "r": "G" if gf > ga else "E" if gf == ga else "P"})
    return out


def _eq_lk(team: str, inner: str, cls: str = "", ok=True) -> str:
    """El equipo enlazado a su ficha (18/12/2026: «en Cómo llegan, los equipos tienen que ser clicables»). `ok` falso
    (un rival de Copa o de Europa, que no tiene ficha) lo deja como texto."""
    from .equipos import tslug
    c = f" {cls}" if cls else ""
    return (f"<a class='eq-lk{c}' href='#{tslug(team)}'>{inner}</a>" if ok else f"<span class='{cls}'>{inner}</span>" if cls
            else f"<span>{inner}</span>")


def estado_html(home: str, away: str, before, actual: str = "") -> str:
    """Cómo llegan los dos equipos, para decidir un signo: entrenador, puesto general / en casa / fuera, rasgos y los
    últimos partidos en todas las competiciones con casa o avión. `actual` es el texto de «La actualidad» de la previa (Markdown),
    que desde el 21/12/2026 (aprobado) va encima de las cifras de los dos equipos, a todo el ancho del bloque."""
    from . import crests
    from .equipos import tslug
    try:
        from . import entrenadores
        ENT = entrenadores.cargar()
    except Exception:
        ENT = {}
    T = _tablas(before)
    if not T:
        return ""
    MES = ["ene.", "feb.", "mar.", "abr.", "may.", "jun.", "jul.", "ago.", "sep.", "oct.", "nov.", "dic."]

    def col(team, venue):
        g, c, f = _pos(T, "general", team), _pos(T, "casa", team), _pos(T, "fuera", team)
        en = ENT.get(team) or {}
        desde = ""
        if en.get("desde"):
            d = pd.Timestamp(en["desde"])
            desde = f" · desde {MES[d.month - 1]} {d.year}"
        coach = (f"<p class='es-co'><span>Entrenador</span><a class='en-a' href='#ent-{tslug(team)}'><b>{e(_nombre_ent(en['entrenador']))}</b></a>{e(desde)}</p>"
                 if en.get("entrenador") else "")   # como se le conoce, no el nombre legal, y se puede pulsar
        # cada G, E y P se puede tocar para ver contra quién fue (opción A de los bocetos, 18/12/2026): una burbuja con
        # los partidos de ese tramo, con el marcador como fue (el de casa a la izquierda) y enlace a su ficha
        ML = _liga_partidos(team, before)
        VED = {"G": "V", "E": "E", "P": "D"}   # en la web, V/E/D en todo (18/12/2026); por dentro sigue G/E/P
        # 21/12/2026: los goles, con palabras («Goles: 20 a favor, 24 en contra»); antes «· 20-24», que no se entendía
        rec = lambda k, x: ("".join(f"<button type='button' class='es-lt {L}' data-k='{k}{L}' aria-expanded='false'>{x[L.lower()]}{VED[L]}</button>"
                                    if x[L.lower()] else f"<i class='es-lt0'>0{VED[L]}</i>" for L in "GEP")
                            + f"<i class='es-gl'>Goles: <span>{x['gf']} a favor,</span> <span>{x['gc']} en contra</span></i>") if x and x["pj"] else "sin partidos"
        pos = "".join(f"<div class='es-pp{' on' if k == hl else ''}'><b>{x['pos']}.º</b><span>{lab}</span><small>{rec(k, x)}</small></div>"
                      for k, lab, x, hl in (("g", "General", g, ""), ("c", "En casa", c, "c" if venue == "home" else ""),
                                            ("f", "Fuera", f, "f" if venue == "away" else "")) if x)
        if ML:
            filas = "".join(
                f"<a class='es-mt' data-v='{'c' if y['home'] else 'f'}' data-r='{y['r']}' href='#{slug(y['mid'])}-final'>"
                f"{crests.img(y['rival'], 20)}<span>{e(nombres.corto(y['rival']))}</span>"
                f"<span class='es-mv' title='{'En casa' if y['home'] else 'Fuera'}'></span>"   # el dibujo va en el CSS (pesa menos)
                f"<b>{y['hg']}-{y['ag']}</b><small>{y['date']:%d/%m}</small></a>" for y in ML)
            pos += f"<div class='es-pop' hidden><h6></h6><div class='es-mts'>{filas}</div></div>"
        emp = f"<p class='es-e'>Empates: <b>{g['e']}</b> de {g['pj']} en Liga</p>" if g and g["pj"] else ""
        try:
            from . import todas
            cps = "".join(f"<li class='{'si' if c['ok'] is True else 'no' if c['ok'] is False else ''}'><span>{e({'Copa': 'Copa del Rey'}.get(c['comp'], c['comp']))}</span>"
                          f"<b>{e(c['estado'])}</b><small>{e(c['detalle'])}</small></li>" for c in todas.competiciones(team) if c["estado"])
        except Exception:
            cps = ""
        emp += f"<ul class='es-cp'>{cps}</ul>" if cps else ""
        fr = estado_frases(team, T, venue)
        fr_html = f"<ul class='es-f'>{''.join(f'<li>{e(x)}</li>' for x in fr)}</ul>" if fr else ""
        L = _ultimos_todas(team, before, n=60)   # los seis últimos a la vista y el resto con «Ver más» (18/12/2026, pedido suyo)
        li = []
        for i_, x in enumerate(L):
            res = "G" if x["gf"] > x["ga"] or (x["gf"] == x["ga"] and x["pf"] is not None and x["pf"] > (x["pa"] or 0)) else (
                "P" if x["gf"] < x["ga"] or (x["pf"] is not None and x["pf"] < (x["pa"] or 0)) else "E")
            # el marcador como fue: los goles del de casa a la izquierda (18/12/2026, pedido por el usuario)
            sc = (lambda a, b: f"{a}-{b}" if x["home"] else f"{b}-{a}")
            pen = f" <small>({sc(x['pf'], x['pa'])} pen.)</small>" if x["pf"] is not None and x["pa"] is not None else ""
            li.append(f"<li class='{'' if x['comp'] == 'Liga' else 'otra'}{' es-mas' if i_ >= 6 else ''}'{' hidden' if i_ >= 6 else ''}><span class='fr fr-{res}'>{ {'G': 'V', 'E': 'E', 'P': 'D'}[res]}</span>"
                      f"<span class='ek-v' title='{'En casa' if x['home'] else 'Fuera'}'>{ICO_CASA if x['home'] else ICO_AVION}</span>"
                      f"<span class='ek-c'>{e(x['comp'])}</span>{_eq_lk(x['rival'], crests.img(x['rival'], 16) + e(nombres.corto(x['rival'])), 'ek-r', _pos(T, 'general', x['rival']))}"
                      f"<span class='ek-s'>{sc(x['gf'], x['ga'])}{pen}</span><span class='ek-d'>{x['date']:%d/%m}</span></li>")
        mas = (f"<button type='button' class='es-vm' aria-expanded='false' data-n='{len(li) - 6}'>Ver {len(li) - 6} más</button>"
               if len(li) > 6 else "")
        # 21/12/2026 (aprobado, P18): en el móvil la lista va plegada tras el botón «Sus últimos partidos»; en el ordenador, como siempre
        ult = (f"<button type='button' class='es-ub' aria-expanded='false'>Sus últimos partidos</button>"
               f"<h5>Últimos partidos <small>· todas las competiciones</small></h5><div class='es-lw'><ul class='es-l'>{''.join(li)}</ul>{mas}</div>"
               if li else "")
        return (f"<div class='es-t'><h4><a class='eq-lk' href='#{tslug(team)}'>{crests.img(team, 24)}{e(team)}</a>"
                f"<span class='es-tag'>{ICO_CASA + ' juega en casa' if venue == 'home' else ICO_AVION + ' juega fuera'}</span></h4>"
                f"<div class='es-ps'>{pos}</div>{emp}{fr_html}{ult}</div>")
    act = f"<div class='es-act'>{_md(actual, (home, away))}</div>" if (actual or "").strip() else ""
    return f"<div class='panel estado'><h3>Cómo llegan</h3>{act}<div class='es-g'>{col(home, 'home')}{col(away, 'away')}</div></div>"


def baja_motivo(b: dict) -> str:
    """Qué tiene el jugador, en pocas palabras (lo pidió el usuario el 6/12/2026): el motivo apuntado al registrar la baja
    o, si la baja la ha deducido el sistema, lo que se sabe (sanción, no sale en el once)."""
    if b.get("motivo"):
        return str(b["motivo"])
    try:      # la predicción guardada puede ser anterior a que se apuntara el motivo: manda el registro
        from . import bajas as _bj
        for x in _bj.load():
            if x.get("jugador") == b.get("jugador") and x.get("equipo") == b.get("equipo") and x.get("motivo"):
                return str(x["motivo"])
    except Exception:
        pass
    f = str(b.get("fuente", ""))
    if f.startswith("sanción"):
        return "Sancionado por roja" if "roja" in f else "Sancionado por acumulación de amarillas"
    if f == "once ESPN":
        return "Empieza en el banquillo" if b.get("banquillo") else "No está en el once"
    return "Baja confirmada"


def baja_vuelta(b: dict) -> str:
    """«Vuelta prevista: 15 de marzo» si la fuente dio fecha de vuelta (10/12/2026). Manda el registro, que puede ser posterior a la predicción.

    `hasta` es el último día de baja, así que la vuelta es el día siguiente. Si `hasta` es fin de mes («fuera hasta 2027»)
    se dice solo el mes de vuelta, y si es el final de la temporada (30 de junio) no se pone fecha: «fuera el resto de
    la temporada», o nada si el motivo ya lo dice."""
    h = b.get("hasta")
    try:
        from . import bajas as _bj
        for x in _bj.load():
            if x.get("jugador") == b.get("jugador") and x.get("equipo") == b.get("equipo") and x.get("hasta"):
                h = x["hasta"]
    except Exception:
        pass
    if not h:   # sin fecha, pero el motivo dice que no vuelve en lo que queda de curso (21/12/2026)
        return "Vuelta prevista: la próxima temporada" if "resto de la temporada" in baja_motivo(b).lower() else ""
    MES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")
    d = pd.Timestamp(h)
    if (d.month, d.day) == (6, 30):
        return "Vuelta prevista: la próxima temporada" if "temporada" in baja_motivo(b).lower() else "Fuera el resto de la temporada"
    v = d + pd.Timedelta(days=1)
    if v.day == 1:
        return f"Vuelta prevista: {MES[v.month - 1]}"
    return f"Vuelta prevista: {v.day} de {MES[v.month - 1]}"


_re_plazo = re.compile(r"\s*[;,.]\s*(?:fuera hasta|vuelta prevista|vuelve|volverá|no se le espera hasta|baja hasta|de baja hasta|hasta)\b[^;]*$", re.I)


def baja_texto(b: dict) -> str:
    """Motivo y vuelta prevista, sin decir el plazo dos veces: «Esguince de rodilla; vuelta prevista hacia el 10 de enero
    · Vuelta prevista: 10 de enero» pasa a «Esguince de rodilla · Vuelta prevista: 10 de enero» (12/12/2026)."""
    mo, vu = baja_motivo(b), baja_vuelta(b)
    if vu and mo:
        mo = _re_plazo.sub("", mo).strip() or mo
    return " · ".join(x for x in (mo, vu) if x)


def bajas_con_registro(bj: list, home: str, away: str, fecha) -> list:
    """Las bajas de la predicción guardada más las que se han registrado después (el registro manda: una baja apuntada
    hoy se enseña ya, sin esperar a que se recalcule el partido). Solo para partidos por jugar."""
    try:
        from . import bajas as _bj
        f = pd.Timestamp(fecha)
        f = f.tz_localize(None) if f.tzinfo else f
        if f.normalize() < pd.Timestamp.now().normalize():
            return bj
        ya = {(b.get("equipo"), b.get("jugador")) for b in bj}
        extra = [dict(b) for t in (home, away) for b in _bj.active_for(t, f)
                 if (b.get("equipo"), b.get("jugador")) not in ya]
        from . import fichajes as _fc          # la predicción guardada puede ser anterior a la salida
        return _fc.sin_idos(list(bj) + extra, f)
    except Exception:
        return bj


_APERC: dict = {}


def apercibidos(m: pd.DataFrame, mid: str, home: str, away: str) -> dict:
    """{equipo: [jugadores a una amarilla de la sanción]} si este es el próximo partido de liga del equipo (aprobado el
    14/12/2026, «Apercibidos en la previa»). Solo habituales (titulares en tres de cada diez de sus últimos partidos o más),
    del que más juega al que menos; sale del recuento de sanciones ya contrastado con las actas."""
    from . import sanciones
    try:
        if id(m) not in _APERC:
            _APERC.clear()
            _APERC[id(m)] = sanciones.status(m)
        st = _APERC[id(m)]
        pend = m[~m.played.astype(bool)].sort_values("date")
    except Exception:
        return {}
    out = {}
    for t in (home, away):
        q = pend[(pend.home == t) | (pend.away == t)]
        if q.empty or q.iloc[0].match_id != mid:
            continue
        L = [w["jugador"] for w in st.get(t, {}).get("apercibidos", []) if w.get("titularidades", 0) >= 0.3]
        if L:
            out[t] = L[:6]
    return out


def bajas_equipos(bj: list, equipos: list, vacio: bool = True, aperc: dict | None = None) -> str:
    """Las bajas de cada equipo: escudo y nombre del equipo y, debajo, una viñeta por jugador con lo que tiene.
    Con `aperc`, al pie de cada equipo la línea «A una amarilla» con los apercibidos."""
    from . import crests
    aperc = aperc or {}
    out = ""
    for t in equipos:
        L, vistos = [], set()
        for b in bj:
            if b.get("equipo") == t and b["jugador"] not in vistos:
                vistos.add(b["jugador"])
                L.append(b)
        # quien ya está de baja (sancionado o lesionado) no sale también «a una amarilla»
        _nm = lambda x: re.sub(r"[^a-z ]", "", unicodedata.normalize("NFD", str(x)).lower())
        _baja = {_nm(j) for j in vistos}
        ap_t = [j for j in aperc.get(t, []) if _nm(j) not in _baja]
        if not L and not vacio and not ap_t:
            continue
        body = ""
        for i, b in enumerate(L):     # 14/12/2026 («lo de bajas es muy cutre»): una tarjeta por jugador con el icono de lo que
            mo, vu = baja_motivo(b), baja_vuelta(b)   # tiene, el motivo debajo y la vuelta prevista en etiqueta ámbar
            if vu:
                mo = _re_plazo.sub("", mo).strip() or mo
            low = mo.lower()
            tipo = ("rj" if re.search(r"sanci|roja|amarilla", low) else
                    "ls" if re.search(r"lesi|rotura|esguince|molesti|operad|rodilla|muscul|fractura|tobillo|isquio|gemelo|recaída|sobrecarga|pubalgia|ligamento|menisco|cruzado|fibrilar|golpe", low)
                    else "ot")
            vt = ""
            if vu:
                k, _, v = vu.partition(": ")
                vt = f"<em class='bjv'><small>{e(k) if v else 'Vuelta'}</small>{e(v or vu)}</em>"
            body += (f"<li class='bjc {tipo}' style='--i:{i}'><i class='bji' aria-hidden='true'></i>"
                     f"<span class='bjc-t'><b>{jl(b['jugador'], t)}</b><span>{e(mo)}</span></span>{vt}</li>")
        n = f"<em class='bjn'>{len(L)}</em>" if L else ""
        ap = ""
        if ap_t:
            ap = ("<p class='bjap'><i aria-hidden='true'></i><small>A una amarilla</small><span>"
                  + ", ".join(f"<b>{jl(j, t)}</b>" for j in ap_t) + "</span></p>")
        sin = "<p class=bjt-0>Sin bajas confirmadas</p>" if (vacio or not ap) else ""
        out += (f"<div class='bjt'><h5>{crests.img(t, 22)}<span>{e(nombres.corto(t))}</span>{n}</h5>"
                f"{f'<ul>{body}</ul>' if body else sin}{ap}</div>")
    return out


def bajas_cols(bj: list, home: str, away: str, aperc: dict | None = None, titulo: bool = True) -> str:
    """Bajas confirmadas en dos columnas, una por equipo, y los apercibidos al pie de cada una."""
    if not bj and not aperc:
        return ""
    return (f"<div class='bj2'>{'<h4 class=an-h>Bajas</h4>' if titulo else ''}"
            f"<div class='bj2-g'>{bajas_equipos(bj, [home, away], aperc=aperc)}</div></div>")


def clasif_tab(home: str, away: str) -> str:
    return (f"<div class='panel'><h3>Clasificación</h3><div class='cl-tabs' role='group' aria-label='Tabla'>"
            f"<button type='button' data-k='general' aria-pressed='true'>General</button><button type='button' data-k='casa' aria-pressed='false'>En casa</button>"
            f"<button type='button' data-k='fuera' aria-pressed='false'>Fuera</button></div>"
            f"<div class='clasif' data-h='{e(home)}' data-a='{e(away)}'></div>"
            f"<p class='note cl-ley'></p></div>")


def clasif_data_js() -> str:
    """Las tres tablas (general, casa, fuera) una sola vez por página; la pestaña Clasificación de cada partido las pinta."""
    import json as _json
    import json
    T = _tablas(pd.Timestamp.today() + pd.Timedelta(days=1))   # con los partidos de hoy ya jugados
    if not T:
        return ""
    z1, z2, z3 = config.ZONAS_TABLA   # las mismas zonas que la clasificación de Temporada
    data = _json.dumps({k: [[x["t"], x["pj"], x["g"], x["e"], x["p"], x["gf"], x["gc"], x["pts"]] for x in v] for k, v in T.items()},
                       ensure_ascii=False).replace("<", "\\u003c")
    # como la de Jornada (14/12/2026): escudo y enlace, flecha de la última jornada y forma en cuadritos
    from .equipos import tslug as _tsl
    from . import crests
    X = {}
    try:
        m_ = MATCHES_REF.get("m")
        p_ = m_[m_.played & (m_.season == m_[m_.played].season.max())].sort_values("date")
        mv_ = movimiento_tabla(p_)
        for t in {x["t"] for v in T.values() for x in v}:
            q = p_[(p_.home == t) | (p_.away == t)].tail(5)
            # el más reciente, a la izquierda: en la tabla el escudo va a la izquierda (18/12/2026)
            fo = "".join("<i class='" + ("w" if gf > ga else "d" if gf == ga else "l") + "'></i>"
                         for gf, ga in ((r.fthg, r.ftag) if r.home == t else (r.ftag, r.fthg) for r in q.iloc[::-1].itertuples()))
            X[t] = [crests.img(t, 18), _tsl(t), flecha_html(mv_.get(t)), fo]
    except Exception as ex:
        print("[aviso] clasificación de la ficha sin extras:", ex)
    xdata = _json.dumps(X, ensure_ascii=False).replace("<", "\\u003c")
    return f"""<script type="application/json" id="clasif-data">{data}</script><script type="application/json" id="clasif-x">{xdata}</script>
<script>
(function () {{
  const el = document.getElementById("clasif-data"); if (!el) return;
  const XE = document.getElementById("clasif-x"), X = XE ? JSON.parse(XE.textContent) : {{}};
  const D = JSON.parse(el.textContent), Z = [{z1}, {z2}, {z3}], N = {json.dumps([x[:1].upper() + x[1:] for x in config.ZONE_NAMES], ensure_ascii=False)};
  const C = {json.dumps(nombres.CORTO, ensure_ascii=False)};   // en tablas, el nombre corto (Barça, Atlético)
  const esc = s => String(s).replace(/[&<>"]/g, c => ({{"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}}[c]));
  function draw(box, k) {{
    const h = box.dataset.h, a = box.dataset.a, n = D[k].length;
    const zona = i => k !== "general" ? "" : i < Z[0] ? "z1" : i < Z[0] + Z[1] ? "z2" : i >= n - Z[2] ? "z3" : "";
    const ley = box.parentElement.querySelector(".cl-ley");
    if (ley) ley.innerHTML = k === "general" ? `<span class="lz z1"></span>${{N[0]}} <span class="lz z2"></span>${{N[1]}} <span class="lz z3"></span>${{N[2]}}` : "";
    // ordenar por cualquier columna (18/12/2026, pedido suyo): de más a menos, al revés y vuelta al orden de la tabla
    const so = box._so || null, val = (r, c) => c === 8 ? r[5] - r[6] : r[c];
    const filas = D[k].map((r, i) => [r, i]);
    if (so) filas.sort((x, y) => so.d * (val(y[0], so.c) - val(x[0], so.c)) || x[1] - y[1]);
    const th = (c, t) => `<th class="cl-so${{so && so.c === c ? " on" : ""}}" aria-sort="${{so && so.c === c ? (so.d > 0 ? "descending" : "ascending") : "none"}}"><button type="button" data-c="${{c}}">${{t}}</button></th>`;
    box.innerHTML = `<div class="tbl-wrap"><table class="cl-t${{so ? " cl-ord" : ""}}"><thead><tr><th>#</th><th class="l">Equipo</th>${{th(1, "PJ")}}${{th(2, "G")}}${{th(3, "E")}}${{th(4, "P")}}${{th(5, "GF")}}${{th(6, "GC")}}${{th(8, "DG")}}${{th(7, "Pts")}}${{k === "general" ? '<th class="cl-fo-h">Forma</th>' : ""}}</tr></thead><tbody>` +
      filas.map(([r, i], j) => `<tr class="${{zona(i)}}${{r[0] === h || r[0] === a ? " me" : ""}}" style="--i:${{j}}"><td>${{so ? j + 1 : i + 1}}</td><td class="l">${{X[r[0]] ? `<a class="cl-tm" href="#${{X[r[0]][1]}}">${{X[r[0]][0]}}<span>${{esc(C[r[0]] || r[0])}}</span></a>${{k === "general" ? X[r[0]][2] : ""}}` : esc(C[r[0]] || r[0])}}</td><td>${{r[1]}}</td><td>${{r[2]}}</td><td>${{r[3]}}</td><td>${{r[4]}}</td><td>${{r[5]}}</td><td>${{r[6]}}</td><td>${{r[5] - r[6] > 0 ? "+" : ""}}${{r[5] - r[6]}}</td><td><b>${{r[7]}}</b></td>${{k === "general" ? `<td class="cl-fo">${{X[r[0]] ? X[r[0]][3] : ""}}</td>` : ""}}</tr>`).join("") +
      `</tbody></table></div>`;
    box._k = k;
  }}
  const mueve = (box, k) => {{   // 25/12/2026: las filas se deslizan a su puesto (futbol/anima.py)
    const f = () => draw(box, k);
    if (window.LabFlip) window.LabFlip(box, f, r => (r.cells[1].querySelector(".cl-tm span") || r.cells[1]).textContent, r => r.querySelector("td b")); else f();
  }};
  window.LabClasif = box => {{ box.dataset.done = "1"; draw(box, "general");
    box.addEventListener("click", ev => {{
      const b = ev.target.closest(".cl-so button"); if (!b) return;
      const c = +b.dataset.c, so = box._so;
      box._so = !so || so.c !== c ? {{c, d: 1}} : so.d > 0 ? {{c, d: -1}} : null;
      mueve(box, box._k || "general");
      if (!window.LabFlip) box.querySelector("table").classList.add("cl-anim");
    }});
    box.parentElement.querySelectorAll(".cl-tabs button").forEach(b => b.addEventListener("click", () => {{
      box.parentElement.querySelectorAll(".cl-tabs button").forEach(x => x.setAttribute("aria-pressed", String(x === b))); mueve(box, b.dataset.k); }})); }};
}})();
</script>"""


def _league_teams() -> list[str]:
    m = MATCHES_REF.get("m")
    if m is None:
        return []
    cur = m[m.season == m.season.max()]
    return sorted(set(cur.home) | set(cur.away))


def press_html(home: str, away: str, n: int = 6, por_equipo: bool = False, mas: str = "", bare: bool = False) -> str:
    """Las noticias más relevantes de la semana de los dos equipos, con enlace. Se reparten entre los dos equipos (la mitad
    de cada uno si las hay). Con `por_equipo`, en dos columnas, una por equipo, como el bloque «Cómo llegaban». Con `bare`, sin panel
    ni título (lo pone el capítulo que lo envuelve, como en la ficha jugada) y con `mas` debajo."""
    import json as _json
    from . import crests
    try:
        items = _json.loads((config.DATA_DIR / "news.json").read_text())
    except Exception:
        return ""
    from . import news as _news
    pri = {"sanción": 3, "lesión": 3, "regreso": 2, "entrenador": 2, "crisis": 2, "rotaciones": 1}
    c = [x for x in _news.relevant(items, home, away, days=7, all_teams=_league_teams()) if _en_espanol(x.get("title", ""), x.get("source", ""))]
    c.sort(key=lambda x: (max([pri.get(s_, 0) for s_ in x.get("signals") or []] or [0]), x.get("date", "")), reverse=True)
    seen, cand = set(), []
    for x in c:
        # el mismo titular con y sin el marcador delante («2-0: El Castellón se impone…») es una sola noticia
        k = re.sub(r"^\s*\d{1,2}\s*-\s*\d{1,2}\s*[:.,]\s*", "", x["title"]).strip().lower()[:60]
        if k not in seen:
            seen.add(k)
            cand.append(x)
    # la mitad para cada equipo; lo que le sobre a uno lo aprovecha el otro
    cupo = {home: (n + 1) // 2, away: n // 2}
    elegidas = []
    for x in cand:
        if cupo.get(x["team"], 0) > 0:
            cupo[x["team"]] -= 1
            elegidas.append(x)
    if not por_equipo:
        elegidas += [x for x in cand if x not in elegidas][:n - len(elegidas)]
        orden = {id(x): i for i, x in enumerate(cand)}
        elegidas.sort(key=lambda x: orden[id(x)])

    def li(x):
        tag = ", ".join(x.get("signals") or [])
        link = x.get("link") or ""
        t = f"«{e(x['title'])}»"
        return (f"<li>{crests.img(x['team'], 18)}<div>{(f'<a href={chr(39)}{e(link)}{chr(39)} target=_blank rel=noopener>{t}</a>' if link.startswith('http') else t)}"
                f"<small>{e(x.get('source', ''))} · {pd.Timestamp(x['date']):%d/%m}{(' · ' + e(tag)) if tag else ''}</small></div></li>")
    if not elegidas:
        return ""
    if por_equipo:
        cols = "".join(f"<ul>{''.join(li(x) for x in elegidas if x['team'] == t)}</ul>" for t in (home, away))
        if bare:   # 20/12/2026, ficha jugada: el título lo pone el capítulo «En la prensa esa semana»
            return f"<div class='press press2'><div class='pr2'>{cols}</div>{mas}</div>"
        # un subtítulo (el título de bloque ya lo pone el capítulo)
        return f"<div class='panel press press2'><h4 class='an-h'>En la prensa esa semana</h4><div class='pr2'>{cols}</div></div>"
    # 20/12/2026, orden nuevo de la ficha, aprobado por el usuario: abierto, y al final el desplegable con todas las noticias (`mas`)
    return (f"<div class='panel press'><h3>En la prensa esta semana</h3>"
            f"<ul>{''.join(li(x) for x in elegidas)}</ul>{mas}</div>")


def surprises_html(mid: str, d: dict | None, home: str, away: str, score) -> str:
    """Lo que no esperábamos, contado en frases normales (solo lo que de verdad fue raro)."""
    items = []
    gh, ga = score
    if d:
        pr = d.get("prob_resultado")
        if pr is not None and pr < 0.4:
            if gh == ga:
                items.append((pr, f"Acabó en empate, y solo le dábamos un {pct(pr)} de opciones."))
            else:
                w = home if gh > ga else away
                items.append((pr, f"Ganó {nombres.el(w)}, que solo tenía un {pct(pr)} de opciones."))
        pm = d.get("prob_marcador_real")
        if pm is not None and pm < 0.04 and gh + ga >= 4:
            items.append((pm + 0.02, f"El {gh}-{ga} era un marcador muy raro: le dábamos un {pct(pm, 1).replace('.', ',')}."))
    try:
        from . import errores
        R = errores.records(MATCHES_REF["m"])
        R = R[(R.match_id == mid) & (R.stat != "1X2")]
        who = {"home_goals": (home, "goles"), "away_goals": (away, "goles"), "hc": (home, "córners"), "ac": (away, "córners"),
               "hcards": (home, "tarjetas"), "acards": (away, "tarjetas"), "hst": (home, "tiros a puerta"), "ast": (away, "tiros a puerta"),
               "hs": (home, "tiros"), "as": (away, "tiros"), "fouls": (None, "faltas entre los dos")}
        for x in R.itertuples():
            if x.z == x.z and abs(x.z) >= 1.8 and x.stat in who:
                t, what = who[x.stat]
                # como se diría («el Celta vio cinco tarjetas; esperábamos unas dos»), no «hizo 5 tarjetas; esperábamos unos 2,0»
                fem_ = what.startswith(("tarjetas", "faltas"))
                num_ = lambda v: (("cero", "una" if fem_ else "un", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve",
                                   "diez", "once", "doce")[int(v)] if 0 <= int(v) <= 12 else str(int(v)))
                r_ = int(round(x.esperado))
                unos = "unas" if fem_ else "unos"
                if r_ <= 1:      # «esperábamos uno», «casi ninguna», nunca «unos 1,0»
                    unos, esp = "", ("una" if fem_ else "uno") if r_ == 1 else ("casi ninguna" if fem_ else "casi ninguno")
                else:
                    esp = num_(r_)
                verbo = {"goles": "marcó", "córners": "sacó", "tarjetas": "vio", "tiros a puerta": "hizo", "tiros": "hizo"}.get(what, "hizo")
                sg = {"goles": "gol", "córners": "córner", "tarjetas": "tarjeta", "tiros a puerta": "tiro a puerta", "tiros": "tiro",
                      "faltas entre los dos": "falta entre los dos"}
                w_ = sg.get(what, what) if int(x.real) == 1 else what
                if t:
                    txt = (f"{nombres.el(t, True)} {verbo} {num_(x.real)} {w_}; esperábamos {(unos + ' ' + esp).strip()}." if x.real > x.esperado
                           else f"{nombres.el(t, True)} se quedó en {num_(x.real)} {w_}; esperábamos {(unos + ' ' + esp).strip()}.")
                else:
                    txt = f"Hubo {num_(x.real)} {w_}; esperábamos {(unos + ' ' + esp).strip()}."
                items.append((0.2 / abs(x.z), txt))
    except Exception:
        pass
    if not items:
        return ""
    items.sort(key=lambda x: x[0])
    li = "".join(f"<li>{e(t)}</li>" for _, t in items[:4])
    return f"<div class='surp'><h3>Lo que no esperábamos</h3><ul>{li}</ul></div>"


def bar1x2(home: str, away: str, p, fav: int | None = None, real: int | None = None, note: str = "") -> str:
    """1 X 2 en una sola barra: arriba cada opción con su porcentaje, debajo la barra repartida."""
    from . import crests
    from . import nombres
    nm = lambda t: f"<span><u class='b3-f'>{e(t)}</u><u class='b3-s'>{e(nombres.corto(t))}</u></span>"   # en móvil, el nombre corto
    labs = [(crests.img(home, 22) + nm(home)), "<span>Empate</span>", (nm(away) + crests.img(away, 22))]
    q3 = pct3(p)
    top = "".join(f"<div class='b3-l{' on' if i == fav else ''}{' real' if i == real else ''}'>{labs[i]}<b>{q3[i]}%</b>"
                  f"{'<em>Resultado</em>' if i == real else ''}</div>" for i in range(3))
    bar = "".join(f"<i class='s{i}{' on' if i == fav else ''}' style='flex:{max(p[i], .02):.3f}'></i>" for i in range(3))
    return f"<div class='b3'><div class='b3-top'>{top}</div><div class='b3-bar'>{bar}</div>{f'<p class=b3-n>{e(note)}</p>' if note else ''}</div>"


def played_block(home: str, away: str, p, score) -> str:
    if not p:
        return ""
    real = 0 if score[0] > score[1] else (1 if score[0] == score[1] else 2)
    return f"<div class='pb'>{bar1x2(home, away, p, real=real, note='Probabilidades que dimos antes del partido')}</div>"


def movimiento_tabla(pl: pd.DataFrame) -> dict:
    """Puestos que ha subido (+) o bajado (−) cada equipo con la última jornada (opción B de los bocetos de movimiento,
    aprobada el 10/12/2026). 13/12/2026: se cuenta igual que «La tabla en el tiempo» de Temporada, por fechas (cada
    partido entra el día que se jugó) y frente al cierre de la jornada anterior; con una jornada a medias, lo que va de
    ella. Antes se quitaba la jornada entera y, con la 16 a medias, salían flechas distintas en Jornada y Temporada."""
    if pl.empty:
        return {}
    from . import temporada_extra as _tx
    p = pl.copy()
    p["date"] = pd.to_datetime(p.date)
    eqs = sorted(set(p.home) | set(p.away))
    cortes = _tx._cortes(p, eqs)
    if len(cortes) < 2:
        return {}
    antes = {t: i for i, t in enumerate(_tx._tabla(p[p.date <= cortes[-2][1]], eqs)[0])}
    ahora = {t: i for i, t in enumerate(_tx._tabla(p, eqs)[0])}
    return {t: antes[t] - ahora[t] for t in ahora if t in antes}


def flecha_html(d) -> str:
    """Flecha de la clasificación: ▲2 en verde si sube, ▼1 en rojo si baja, «=» si se queda."""
    if d is None:
        return ""
    d = int(d)
    if d == 0:
        return "<i class='mvp eq' title='Mismo puesto que antes de la última jornada'>=</i>"
    n = abs(d)
    q = f"{'Sube' if d > 0 else 'Baja'} {n} puesto{'s' if n > 1 else ''} en la última jornada"
    return f"<i class='mvp {'up' if d > 0 else 'dn'}' title='{q}'>{'▲' if d > 0 else '▼'}{n}</i>"


def standings_html(matches: pd.DataFrame) -> str:
    """Clasificación de la temporada en curso con escudos y zonas."""
    from . import crests
    season = matches[matches.played].season.max()
    p = matches[matches.played & (matches.season == season)]
    st = {}
    for r in p.itertuples():
        for t, gf, ga in ((r.home, r.fthg, r.ftag), (r.away, r.ftag, r.fthg)):
            d = st.setdefault(t, {"pj": 0, "pts": 0, "dg": 0, "gf": 0})
            d["pj"] += 1; d["dg"] += int(gf - ga); d["gf"] += int(gf); d["pts"] += 3 if gf > ga else (1 if gf == ga else 0)
    order = sorted(st, key=lambda t: (-st[t]["pts"], -st[t]["dg"], -st[t]["gf"], t))
    z1, z2, z3 = config.ZONAS_TABLA     # ascenso/playoff/descenso · Champions/Europa/descenso
    n = len(order)
    def zone(i):
        return "z1" if i <= z1 else ("z2" if i <= z1 + z2 else ("z3" if i > n - z3 else ""))
    from .equipos import tslug
    mv = movimiento_tabla(p)
    rows = "".join(f"<tr class='{zone(i)}'><td class='n'>{i}</td><td class='tn'><a href='#{tslug(t)}'>{crests.img(t, 16)}<span>{e(nombres.corto(t))}</span></a>{flecha_html(mv.get(t))}</td>"
                   f"<td>{st[t]['pj']}</td><td>{format(st[t]['dg'], '+d') if st[t]['dg'] else '0'}</td><td class='p'>{st[t]['pts']}</td></tr>" for i, t in enumerate(order, 1))
    names = ("Ascenso directo", "Promoción", "Descenso") if config.SEGUNDA else ("Champions", "Europa", "Descenso")   # como en Temporada
    leg = "".join(f"<span><i class='{c}'></i>{e(nm)}</span>" for c, nm in zip(("z1", "z2", "z3"), names))
    return (f"<div class='box stand' id='clasificacion'><h4><b style='font:inherit'>Clasificación<em class='cl-hoy' hidden> de hoy</em></b></h4><table><thead><tr><th>#</th><th class='l'>Equipo</th><th>PJ</th><th>DG</th><th>Pts</th></tr></thead>"
            f"<tbody>{rows}</tbody></table><div class='leg'>{leg}</div></div>")


_EV: dict = {}


def _espn_event(match_id: str) -> str:
    """Id del partido en ESPN (para enlazar su crónica)."""
    if not _EV:
        try:
            ev = db.load_table("espn_events")
            _EV.update(dict(zip(ev.match_id, ev.event_id.astype(str))))
        except Exception:
            _EV["_"] = ""
    return _EV.get(match_id, "")


def _headline_src(home: str, away: str) -> tuple[str, str, str]:
    """Titular de la semana más relevante para el partido (noticias ya recogidas), con su enlace y su medio."""
    import json as _json
    try:
        items = _json.loads((config.DATA_DIR / "news.json").read_text())
    except Exception:
        return ("", "", "")
    from . import news as _news
    pri = {"sanción": 3, "lesión": 3, "regreso": 2, "entrenador": 1, "crisis": 1}
    cands = [x for x in _news.relevant(items, home, away, days=7, all_teams=_league_teams()) if _en_espanol(x.get("title", ""), x.get("source", ""))]
    cands.sort(key=lambda x: (max([pri.get(s, 0) for s in x.get("signals") or []] or [0]), x.get("date", "")), reverse=True)
    return (cands[0]["title"], cands[0].get("link") or "", cands[0].get("source") or "") if cands else ("", "", "")


def _headline(home: str, away: str) -> tuple[str, str]:
    """Titular de la semana más relevante para el partido y su enlace."""
    return _headline_src(home, away)[:2]


PL_IC_BAJA = ("<svg class='st-pl-ic' viewBox='0 0 24 24' aria-hidden='true'><g transform='rotate(-45 12 12)'>"
              "<rect x='1.5' y='7.5' width='21' height='9' rx='4.5' fill='#fff' stroke='#12263a' stroke-width='1.8'/>"
              "<rect x='8.5' y='7.5' width='7' height='9' fill='#f0b23e' stroke='#12263a' stroke-width='1.8'/>"
              "<circle cx='4.6' cy='12' r='.9' fill='#12263a'/><circle cx='19.4' cy='12' r='.9' fill='#12263a'/></g></svg>")
PL_IC_PREN = ("<svg class='st-pl-ic' viewBox='0 0 24 24' aria-hidden='true'><rect x='3' y='4' width='18' height='16' fill='none' stroke='#12263a' stroke-width='2'/>"
              "<path d='M6 8h12M6 12h7M6 16h7' stroke='#12263a' stroke-width='2'/><rect x='14.5' y='11' width='3.5' height='6' fill='#f0b23e'/></svg>")
PL_CHEV = "<svg viewBox='0 0 12 12' aria-hidden='true'><path d='M2.5 4.5 6 8l3.5-3.5'/></svg>"


def plegado_html(mid: str, home: str, away: str, bj: list | None, pm, news: tuple[str, str, str]) -> str:
    """Datos de debajo del Partido de la jornada en una franja baja (opción E, elegida el 10/12/2026): cuántas bajas
    hay (se despliegan con su motivo al pulsar «Ver»), el último enfrentamiento y el titular de la semana.
    `bj` es None si el partido ya se jugó (entonces no se enseñan bajas)."""
    from . import crests
    cells, peso, det = [], [], ""
    if bj is not None:
        if bj:
            n = len(bj)
            # en una frase («las dos del Madrid», «una del Barça y dos del Madrid»), no «Real Madrid 2» (10/12/2026)
            cu = [(t, sum(1 for b in bj if b.get("equipo") == t)) for t in (home, away)]
            cu = [(t, k) for t, k in cu if k]
            num = lambda k: ("una", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez")[k - 1] if 1 <= k <= 10 else str(k)
            if len(cu) == 1:
                t, k = cu[0]
                por = [e(nombres.del_(t)) if k == n == 1 else f"{'las dos' if k == 2 else 'todas'} {e(nombres.del_(t))}"] if k == n else []
            else:
                por = [" y ".join(f"{num(k)} {e(nombres.del_(t))}" for t, k in cu)]
            did = "stpl-" + slug(mid)[2:]
            cells.append(f"<button type='button' class='st-pl-b' aria-expanded='false' aria-controls='{did}'>{PL_IC_BAJA}"
                         f"<span class='st-pl-tx'><b>{n} baja{'s' if n != 1 else ''}</b><small>{''.join(por)}</small></span>"
                         f"<i class='st-pl-v'>{PL_CHEV}</i></button>")
            det = f"<div class='st-pl-d' id='{did}' hidden><div class='bj-f'>{bajas_equipos(bj, [home, away], vacio=False)}</div></div>"
        else:
            cells.append(f"<div>{PL_IC_BAJA}<span class='st-pl-tx'><b>Sin bajas destacadas</b></span></div>")
        peso.append(".9fr")
    if pm is None:
        cells.append("<div><span class='st-pl-tx'><small>Último enfrentamiento</small><b>Sin precedentes recientes</b></span></div>")
    else:
        href, ext = "", False
        if _summary(pm.match_id):
            CRON_NEEDED.add(pm.match_id)
            href = f"#cr-{slug(pm.match_id)[2:]}"
        else:
            eid = _espn_event(pm.match_id)
            if eid:
                href, ext = f"https://www.espn.com/soccer/match/_/gameId/{eid}", True
        g1, g2 = int(pm.fthg), int(pm.ftag)
        mes = f"{MESES_L[pm.date.month - 1].capitalize()} de {pm.date.year}"
        inner = (f"<span class='st-pl-u'>{crests.img(pm.home, 24)}<span class='st-pl-s'>{g1}<i>-</i>{g2}</span>{crests.img(pm.away, 24)}</span>"
                 f"<span class='st-pl-tx'><small>Último enfrentamiento</small><b>{mes}{' →' if href else ''}</b></span>")
        if href:
            lab = f"Último enfrentamiento: {e(pm.home)} {g1}-{g2} {e(pm.away)}, {mes.lower()}. Ver la crónica"
            cells.append(f"<a href='{e(href)}' aria-label='{lab}'" + (" target='_blank' rel='noopener'" if ext else "") + f">{inner}</a>")
        else:
            cells.append(f"<div>{inner}</div>")
    peso.append("1fr")
    tit, lk, src = news
    if tit:
        pie = " · ".join(x for x in (e(src), "Leer →" if lk.startswith("http") else "") if x)
        inner = f"{PL_IC_PREN}<span class='st-pl-tx'><b class='q'>«{e(tit)}»</b>" + (f"<small>{pie}</small>" if pie else "") + "</span>"
        cells.append(f"<a href='{e(lk)}' target='_blank' rel='noopener'>{inner}</a>" if lk.startswith("http") else f"<div>{inner}</div>")
        peso.append("1.25fr")
    cols = " ".join(f"minmax(0, {w})" for w in peso)
    return f"<div class='st-pl'><div class='st-pl-r' style='grid-template-columns:{cols}'>{''.join(cells)}</div>{det}</div>"


def jugado_html(mid: str, sid: str, home: str, away: str, score) -> str:
    """Tira de debajo del Partido de la jornada cuando ya se ha jugado (20/12/2026, B1 de la revisión): lo de antes del partido
    (cara a cara, bajas, titular) ya no vale, así que enseña los goleadores con su minuto y el paso a la crónica."""
    from . import crests, analyst
    try:
        gh, ga = _goles_cabecera(mid, home, away, score)
    except Exception:
        gh, ga = [], []
    def lado(t, g):
        if not g:
            return ""
        return f"<span class='pj-eq'>{crests.img(t, 18)}<span class='pj-n'>{' · '.join(g)}</span></span>"
    cuerpo = lado(home, gh) + lado(away, ga) or "<span class='pj-n'>Sin goles</span>"
    try:
        cr = bool(analyst.load_cronica(mid))
    except Exception:
        cr = False
    enlace = (f"<a class='q-lnk st-pl-cr' href='#{sid}' data-ft-go='cronica'>Leer la crónica →</a>" if cr else
              f"<a class='q-lnk st-pl-cr' href='#{sid}'>Ver el partido →</a>")
    return (f"<div class='st-pl st-pl-j'><div class='st-pl-r' style='grid-template-columns:minmax(0,1fr) auto'>"
            f"<div class='st-pl-g'><small>Goles</small>{cuerpo}</div>{enlace}</div></div>")


FEATURED = config.DATA_DIR / "partido_jornada.json"


def featured_match(md: int, J: dict) -> dict | None:
    """Partido de la jornada: se elige una vez (los dos equipos con más puntos al empezar la jornada) y se
    mantiene toda la jornada, aunque ya se haya jugado."""
    import json as _json
    infos = [x["info"] for x in J["up"] + J["done"] if x.get("info")]
    if not infos:
        return None
    m = MATCHES_REF.get("m")
    season = m[m.played].season.max() if m is not None else ""
    key = f"{season}-{md}"
    saved = _json.loads(FEATURED.read_text()) if FEATURED.exists() else {}
    mid = saved.get(key)
    def vigente(x):
        # jornada con un aplazado pendiente: no se destaca un partido jugado hace semanas, sino el que falta
        pend = [y["info"] for y in J["up"] if y.get("info")]
        k0 = pd.Timestamp(x["ko"]) if x.get("ko") else None
        if not pend or k0 is None or x in pend:
            return x
        k0 = k0.tz_localize("Europe/Madrid") if k0.tzinfo is None else k0
        return pend[0] if pd.Timestamp.now(tz="Europe/Madrid") - k0 > pd.Timedelta(days=7) else x
    hit = [x for x in infos if x["mid"] == mid]
    if hit:
        return vigente(hit[0])
    pts = {}
    if m is not None:
        before = m[m.played & (m.season == season) & (pd.to_numeric(m.matchday, errors="coerce") < md)]
        for r in before.itertuples():
            for t, gf, ga in ((r.home, r.fthg, r.ftag), (r.away, r.ftag, r.fthg)):
                pts[t] = pts.get(t, 0) + (3 if gf > ga else (1 if gf == ga else 0))
    x = max(infos, key=lambda x: (pts.get(x["home"], 0) + pts.get(x["away"], 0), -abs((x["p"] or (0, 0, 0))[0] - (x["p"] or (0, 0, 0))[2])))
    # solo se fija cuando todos los partidos de la jornada tienen ya su predicción: el 1/12 se fijó el Elche-Sevilla
    # para la 16 porque era el único dentro del horizonte del modelo (arreglado el 10/12/2026)
    if len(infos) == len(J["up"]) + len(J["done"]):
        saved[key] = x["mid"]
        FEATURED.parent.mkdir(parents=True, exist_ok=True)
        FEATURED.write_text(_json.dumps(saved, ensure_ascii=False, indent=1))
    return vigente(x)


def stadium_svg(tc: str, uid: str = "") -> str:
    """Estadio visto desde arriba: gradas de dos anillos con el color del local, pasillos, focos,
    vallas publicitarias y un campo con las medidas reales (105 x 68)."""
    k = 660 / 105
    x0, y0, W, H = 170, 300 - 34 * k, 660, 68 * k
    pa_d, pa_w, ga_d, ga_w, ps, r = 16.5 * k, 40.32 * k, 5.5 * k, 18.32 * k, 11 * k, 9.15 * k
    dx = pa_d - ps
    dy = (r * r - dx * dx) ** .5
    L = "#ffffff"
    stripes = "".join(f'<rect x="{146 + i * 59:.1f}" y="66" width="59" height="468" fill="#000" opacity=".07"/>' for i in range(0, 12, 2))
    aisles = "".join(f'<line x1="{x}" y1="6" x2="{x}" y2="60"/><line x1="{x}" y1="540" x2="{x}" y2="594"/>' for x in range(190, 830, 70))
    aisles += "".join(f'<line x1="6" y1="{y}" x2="140" y2="{y}"/><line x1="860" y1="{y}" x2="994" y2="{y}"/>' for y in (150, 240, 360, 450))
    aisles += '<line x1="30" y1="30" x2="146" y2="66"/><line x1="970" y1="30" x2="854" y2="66"/><line x1="30" y1="570" x2="146" y2="534"/><line x1="970" y1="570" x2="854" y2="534"/>'
    lights = "".join(f'<circle cx="{cx}" cy="{cy}" r="34" fill="url(#lg{uid})"/><rect x="{cx - 9}" y="{cy - 5}" width="18" height="10" fill="#e9eef2" stroke="#1b232c"/>'
                     for cx, cy in ((44, 40), (956, 40), (44, 560), (956, 560)))
    def end(side):
        sx = x0 if side < 0 else x0 + W
        g = sx + side * 0  # línea de gol
        pa = (sx - pa_d, sx) if side > 0 else (sx, sx + pa_d)
        ga = (sx - ga_d, sx) if side > 0 else (sx, sx + ga_d)
        spot = sx - side * ps
        arcx = sx - side * pa_d
        sweep = 1 if side < 0 else 0
        return (f'<rect x="{min(pa):.1f}" y="{300 - pa_w / 2:.1f}" width="{pa_d:.1f}" height="{pa_w:.1f}"/>'
                f'<rect x="{min(ga):.1f}" y="{300 - ga_w / 2:.1f}" width="{ga_d:.1f}" height="{ga_w:.1f}"/>'
                f'<circle cx="{spot:.1f}" cy="300" r="2.6" fill="{L}"/>'
                f'<path d="M{arcx:.1f},{300 - dy:.1f} A{r:.1f},{r:.1f} 0 0 {sweep} {arcx:.1f},{300 + dy:.1f}"/>'
                f'<rect x="{g + (0 if side > 0 else -11):.1f}" y="{300 - 3.66 * k:.1f}" width="11" height="{7.32 * k:.1f}" fill="url(#net{uid})" stroke-width="2"/>')
    corners = "".join(f'<path d="M{cx + sx * 6:.1f},{cy} A6,6 0 0 {sw} {cx},{cy + sy * 6:.1f}"/>'
                      for cx, cy, sx, sy, sw in ((x0, y0, 1, 1, 1), (x0 + W, y0, -1, 1, 0), (x0, y0 + H, 1, -1, 0), (x0 + W, y0 + H, -1, -1, 1)))
    return f"""<svg class="st-svg" viewBox="0 0 1000 600" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
<defs><pattern id="seat{uid}" width="7" height="6" patternUnits="userSpaceOnUse"><rect width="5" height="3" fill="#000" opacity=".22"/><rect y="3" width="5" height="1" fill="#fff" opacity=".12"/></pattern>
<pattern id="net{uid}" width="4" height="4" patternUnits="userSpaceOnUse"><path d="M0,0 L4,4 M4,0 L0,4" stroke="#fff" stroke-width=".6" opacity=".7"/></pattern>
<radialGradient id="lg{uid}"><stop offset="0" stop-color="#fffbe0" stop-opacity=".9"/><stop offset=".35" stop-color="#fffbe0" stop-opacity=".35"/><stop offset="1" stop-color="#fffbe0" stop-opacity="0"/></radialGradient>
<linearGradient id="sh{uid}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#000" stop-opacity=".28"/><stop offset=".18" stop-color="#000" stop-opacity="0"/></linearGradient></defs>
<rect width="1000" height="600" rx="92" fill="#1b232c"/>
<rect x="8" y="8" width="984" height="584" rx="86" fill="{tc}"/><rect x="8" y="8" width="984" height="584" rx="86" fill="#000" opacity=".28"/>
<rect x="74" y="32" width="852" height="536" rx="58" fill="{tc}"/>
<rect x="8" y="8" width="984" height="584" rx="86" fill="url(#seat{uid})"/>
<rect x="74" y="32" width="852" height="536" rx="58" fill="none" stroke="#c9d1d8" stroke-width="5"/>
<g stroke="#c9d1d8" stroke-width="3" opacity=".75">{aisles}</g>
{lights}
<rect x="138" y="58" width="724" height="484" fill="#0e1a26"/>
<rect x="146" y="66" width="708" height="468" fill="#3f8a4f"/>{stripes}
<rect x="146" y="66" width="708" height="468" fill="url(#sh{uid})"/>
<g fill="none" stroke="{L}" stroke-width="2.4" opacity=".88">
<rect x="{x0}" y="{y0:.1f}" width="{W}" height="{H:.1f}"/><line x1="500" y1="{y0:.1f}" x2="500" y2="{y0 + H:.1f}"/>
<circle cx="500" cy="300" r="{r:.1f}"/><circle cx="500" cy="300" r="2.6" fill="{L}"/>{end(-1)}{end(1)}{corners}</g></svg>"""


def hero_html(x: dict | None, res: dict, label: str = "Partido de la jornada", link: bool = True, foot: bool = True,
              side: str | None = None) -> str:
    """Partido sobre el estadio: por jugar, % de victoria de cada uno; jugado, el marcador."""
    from . import crests, sanciones
    if not x:
        return ""
    m = MATCHES_REF.get("m")
    home, away, mid, ko, score, p = x["home"], x["away"], x["mid"], x["ko"], x["score"], x["p"]
    ok_p = p is not None and all(v == v for v in p)
    try:
        kk = pd.Timestamp(ko)
        kk = kk.tz_convert("Europe/Madrid") if kk.tzinfo else kk
        when = _day_label(kk) + (f" · {kk:%H:%M}" if kk.hour or kk.minute else (" · hora por confirmar" if score is None else ""))
    except Exception:
        when = ""
    if score is not None:
        mid_html = f"<div class='hsc'>{score[0]}<i>-</i>{score[1]}</div>"
        lh_ = la_ = ""
        when = "Final · " + when
    else:
        hh = when.split(" · ")[-1] if " · " in when else "vs"
        mid_html = (f"<div class='hdr'><small>Empate</small>{pct(p[1])}</div>" if ok_p else f"<div class='hdr'>{e(hh)}</div>")
        lh_, la_ = "", ""
    foot_html = ""
    if foot:
        bj = []
        if score is None:
            try:
                st = sanciones.status(m)
                # 13/12/2026: la sanción se cumple en el próximo partido del equipo; en el de una jornada más adelante no
                # cuenta (Oier Luengo salía como baja del Burgos–Girona de la 19 y la cumple hoy ante el Mallorca)
                pend = m[~m.played.astype(bool)].sort_values("date")
                def _es_proximo(t):
                    q = pend[(pend.home == t) | (pend.away == t)]
                    return q.empty or q.iloc[0].match_id == mid
                for t in (home, away):
                    if not _es_proximo(t):
                        continue
                    for s_ in st.get(t, {}).get("sancionados", []):
                        if s_["titularidades"] >= 0.5:
                            bj.append({"equipo": t, "jugador": s_["jugador"], "fuente": f"sanción: {s_['motivo']}"})
            except Exception:
                pass
            for b in res.get("bajas", {}).get(mid, []):
                if not str(b.get("fuente", "")).startswith("sanción") and b["jugador"] not in {x["jugador"] for x in bj}:
                    bj.append(b)
            bj = bajas_con_registro(bj, home, away, ko if ko is not None and ko == ko else pd.Timestamp.now())
        prev_m = m[m.played & (m.match_id != mid) & (((m.home == home) & (m.away == away)) | ((m.home == away) & (m.away == home)))].sort_values("date").tail(1)
        if score is not None:   # B1 (20/12/2026): jugado, la tira ya no habla de antes del partido
            foot_html = jugado_html(mid, x["sid"], home, away, score)
        else:
            foot_html = plegado_html(mid, home, away, bj, prev_m.iloc[0] if len(prev_m) else None,
                                     _headline_src(home, away))
    attrs = (f' data-href="#{x["sid"]}" role="link" tabindex="0" aria-label="Ver la ficha de {e(home)} - {e(away)}"' if link else "")
    side_html = side if side is not None else ""
    return photo_hero(home, away, label, when, (f'<div class="hsc">{score[0]}<i>-</i>{score[1]}</div>' if score is not None else
                      "<div class='hvs'>vs</div>"), lh_, la_, side_html, attrs, link,
                      probs=tuple(p) if (score is None and ok_p) else None) + foot_html


_GK = ("#f5c400", "#ff7a1a", "#e8338f", "#22262b", "#8a4dff", "#22c3e6", "#f2f2f2")   # sin verdes: se perderían en el césped


def _gk_colors(kh: tuple, ka: tuple) -> tuple[str, str]:
    """Camiseta de portero (no la oficial): un color liso que se distinga de las dos equipaciones y del otro portero."""
    def rgb(c):
        c = str(c).lstrip("#")
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)) if len(c) == 6 else (128, 128, 128)
    def lejos(c, otros):
        return min(sum((a - b) ** 2 for a, b in zip(rgb(c), rgb(o))) ** .5 for o in otros) if otros else 999
    usados = [kh[0], kh[1], ka[0], ka[1], "#3f8a4f"]   # también lejos del césped
    out = []
    for _ in range(2):
        c = max(_GK, key=lambda x: lejos(x, usados + out))
        out.append(c)
    return out[0], out[1]


def _kit_defs(kh: tuple, ka: tuple, uid: str) -> str:
    out = []
    for sd, (base, sec, pat) in (("home", kh), ("away", ka)):
        if pat == "rayas":
            inner = f"<rect width='1' height='1' fill='{base}'/>" + "".join(f"<rect x='{x:.3f}' width='0.125' height='1' fill='{sec}'/>" for x in (0.125, 0.375, 0.625, 0.875))
        elif pat == "franja":
            inner = f"<rect width='1' height='1' fill='{base}'/><rect y='0.36' width='1' height='0.22' fill='{sec}'/>"
        elif pat == "banda":
            inner = f"<rect width='1' height='1' fill='{base}'/><polygon points='0.05,0 0.35,0 1,0.75 1,1 0.85,1' fill='{sec}'/>"
        else:
            inner = f"<rect width='1' height='1' fill='{base}'/>"
        out.append(f"<pattern id='lk-{sd}-{uid}' patternContentUnits='objectBoundingBox' width='1' height='1'>{inner}</pattern>")
    return "<defs>" + "".join(out) + "</defs>"


def stadium_name(team: str) -> str:
    from . import fotos
    return fotos.name(team)


def _form_chips(team: str, before, side: str = "a") -> tuple[str, dict]:
    m = MATCHES_REF.get("m")
    if m is None:
        return "", {}
    kn = pd.Timestamp(before)
    kn = (kn.tz_convert("Europe/Madrid").tz_localize(None) if kn.tzinfo else kn).normalize()
    g = m[m.played & ((m.home == team) | (m.away == team)) & (m.date < kn)].sort_values("date").tail(5)
    out = []
    for i, r in enumerate(g.itertuples()):
        casa = r.home == team
        gf, ga = (int(r.fthg), int(r.ftag)) if casa else (int(r.ftag), int(r.fthg))
        x = "G" if gf > ga else ("E" if gf == ga else "P")
        # 18/12/2026: letra V/E/D y, al pulsar, el globo con los cinco partidos (tema.fm_i)
        out.append(_tema_fm(x, i == len(g) - 1, len(g) - 1 - i, nombres.corto(r.away if casa else r.home), gf, ga, casa,
                            f"{r.date:%d/%m}", slug(r.match_id) if r.season == m.season.max() else "",
                            _tema_cid(_crx.img(r.away if casa else r.home, 20))))
    chips = "".join(out[::-1] if side == "h" else out)   # el más reciente, junto al escudo
    return chips, season_stats(team, kn)


def _sections(md: str) -> dict:
    out, cur = {}, None
    for line in (md or "").splitlines():
        if line.startswith("## "):
            cur = line[3:].strip().lower()
            out[cur] = []
        elif cur is not None and line.strip():
            out[cur].append(line.strip())
    return out


def plan_html(doc: dict | None, an, home: str, away: str) -> str:
    """«El partido en 30 segundos» (antes «El planteamiento»): lo esencial de la previa (cómo se espera el partido y sus claves),
    con enlace a la previa entera. 20/12/2026, orden nuevo de la ficha, aprobado por el usuario: va abierto y con los nombres
    de jugadores y entrenadores pulsables (el mismo enlazador que los textos de la previa en Análisis)."""
    import re as _re
    nom = lambda t: _enlaza_nombres(t, (home, away))
    body = ""
    if doc and doc.get("previa"):
        S = _sections(doc["previa"])
        # las previas nuevas llaman a estos apartados «La lectura en tres frases» y «Dónde se decide»
        intro = " ".join((S.get("planteamiento esperado") or S.get("la lectura en tres frases") or [])[:2])
        intro = _re.sub(r"\*\*(.+?)\*\*", r"\1", intro)
        claves = []
        for l in (S.get("claves") or S.get("dónde se decide") or [])[:3]:
            m_ = _re.search(r"\*\*(.+?)\*\*\s*(.*)", l)
            if m_:
                first = _re.split(r"(?<=[.!?])\s", m_.group(2).strip(), maxsplit=1)[0]
                claves.append(f"<li><b>{e(m_.group(1).rstrip('.'))}.</b> {nom(first)}</li>")
        bajas = [nom(_re.sub(r"^- ", "", l)) for l in S.get("bajas", [])[:2]]
        body = (f"<p>{nom(intro)}</p>" if intro else "") + (f"<ul class='pl-k'>{''.join(claves)}</ul>" if claves else "")
        if bajas:
            body += "<p class='pl-b'><b>Bajas.</b> " + " ".join(bajas) + "</p>"
        body += "<button type='button' class='go-tab' data-go='analisis'>Leer la previa completa →</button>"
    elif an is not None and an.style_for.get(home) and an.style_for.get(away):
        sh, sa = an.style_for[home], an.style_for[away]
        ph, pa = sh.get("possessionPct"), sa.get("possessionPct")
        if ph and pa:
            quien = home if ph > pa else away
            from . import nombres as _nm
            body = (f"<p>{e(_nm.el(quien, True))} es el que más suele tener el balón ({max(ph, pa):.0f} % de media frente a {min(ph, pa):.0f} %). "
                    f"La previa se publica antes del partido.</p>")
    return f"<div class='panel plan'><h3>El partido en 30 segundos</h3>{body or '<p class=note>La previa se publica antes del partido.</p>'}</div>"


def llegan_html(home: str, away: str, before, n: int = 3, bare: bool = False) -> str:
    """Cómo llegan: los datos más llamativos de cada equipo antes del partido."""
    from . import crests
    H, A = team_facts(home, before, "home")[:n], team_facts(away, before, "away")[:n]
    if not H and not A:
        return ""
    col = lambda t, L: (f"<div><h4>{_eq_lk(t, crests.img(t, 20) + e(nombres.corto(t)))}</h4><ul>" + "".join(f"<li>{_fact(x, t)}</li>" for x in L) + "</ul></div>")
    if bare:
        return f"<div class='facts2 llegan'><div class='f2'>{col(home, H)}{col(away, A)}</div></div>"
    return f"<div class='panel facts2 llegan'><h3>Cómo llegan</h3><div class='f2'>{col(home, H)}{col(away, A)}</div></div>"


VC_PLAY = "<svg viewBox='0 0 20 20' aria-hidden='true'><path d='M6 4l10 6-10 6z'/></svg>"
VC_SAL = ("<svg class='vc-sal' viewBox='0 0 20 20' aria-hidden='true'><path d='M8 4H4v12h12v-4M11 3h6v6M17 3l-8 8'/></svg>")


def video_html(r) -> str:
    """El resumen en vídeo que publica LaLiga en su canal oficial de YouTube, en formato «Pantalla» (elegido el 10/12/2026
    entre Pantalla, Franja azul y En la cabecera): una tarjeta como la imagen de un vídeo, con otra foto del estadio del
    local, los escudos con el marcador y el play ámbar en grande."""
    import re as _re
    from . import crests, fotos, videos
    try:
        url, exacto = videos.link(r.home, r.away, r.date, int(r.fthg), int(r.ftag))
    except Exception:
        return ""
    canal = "LALIGA HYPERMOTION" if config.SEGUNDA else "LALIGA EA SPORTS"
    # el canal va aparte: en el móvil se esconde para que el texto no pise el play
    t, sub = ("Ver el resumen", "Vídeo oficial") if exacto else ("Buscar el resumen", "Canal oficial")
    # otra foto que la de la cabecera (la de la Portada), si la hay; sin foto, el azul con el color del club
    fn = fotos.variante(r.home, 2)[0] if fotos.load().get(r.home) else ""
    ph = (f"<span class='vc-ph ft' style=\"{fotos.estilo(fn, 16 / 9, 16 / 9)}--ft:url(fotos/{fn})\"></span>" if fn
          else f"<span class='vc-ph' style='--cc:{crests.color(r.home)}'></span>")
    cr = lambda tm: _re.sub(r' data-t="[^"]*"', "", crests.img(tm, 44))   # dentro del enlace, el escudo no lleva a la ficha del equipo
    return (f"<a class='vcard' href='{e(url)}' target='_blank' rel='noopener' aria-label='{e(t)} {e(r.home)}-{e(r.away)} en YouTube'>{ph}"
            f"<span class='vc-mk'>{cr(r.home)}<b>{int(r.fthg)}<i></i>{int(r.ftag)}</b>{cr(r.away)}</span>"
            f"<span class='vc-pl'>{VC_PLAY}</span>"
            f"<span class='vc-tt'><small>{e(sub)}<span class='vc-cn'> · {e(canal)}</span></small><b>{e(t)}</b></span>"
            f"<span class='vc-yt'><span class='vc-ytn'>YouTube</span> {VC_SAL}</span></a>")


try:      # el resumen corto de «Cómo fue» lo escribe otro módulo (21/12/2026); sin él, el primer párrafo de la crónica
    from .como_fue import texto as _cf_texto
except ImportError:
    _cf_texto = lambda _mid: None


def como_fue_html(r, bare: bool = False) -> str:
    """Cómo fue: lo esencial de la crónica, con enlace a la crónica entera."""
    import re as _re
    from . import analyst
    c = analyst.load_cronica(r.match_id)
    try:      # 21/12/2026 (P19): el resumen corto guardado de este partido (futbol/como_fue.py), si ya existe y lo hay
        cf_txt = (_cf_texto(r.match_id) or "").strip()
    except Exception as ex:
        print(f"[aviso] resumen de «Cómo fue» ({r.home}-{r.away}): {ex}")
        cf_txt = ""
    if not c and not cf_txt:
        return ""
    if cf_txt:
        from .jornada_resumen import resalta as _resalta
        eqs = (r.home, r.away)
        ver = ("<button type='button' class='go-tab' data-go='cronica'>Leer la crónica completa →</button>" if c else "")
        inner = "".join(f"<p class=cf-t>{_resalta(_re_bold(_enlaza_nombres(x.strip(), eqs)), eqs)}</p>"
                        for x in cf_txt.split("\n\n") if x.strip()) + ver
        return f"<div class='cf'>{inner}</div>" if bare else f"<div class='panel plan'><h3>Cómo fue</h3>{inner}</div>"
    # lo que pasó (Resultado) y cómo quedó la lectura (Comparación); la previsión ya está en la cabecera
    partes = {}
    for para in _re.split(r"\n\s*\n", c.get("cronica", "")):
        m_ = _re.match(r"\*\*([^*:]+):?\*\*:?\s*(.*)", para.strip(), _re.S)
        if m_:
            partes[m_.group(1).strip().lower()] = m_.group(2).strip()
    corta = lambda t, n: " ".join(_re.split(r"(?<=[.!?])\s", t)[:n])
    if partes.get("resultado") or partes.get("comparación"):
        frases = [x[:1].upper() + x[1:] for x in (corta(partes.get("resultado", ""), 2), corta(partes.get("comparación", ""), 2)) if x]
    else:
        txt = _re.sub(r"^Previsión \(predicción real antes del inicio\):\s*", "", c.get("cronica", "").split("\n")[0])
        frases = [corta(txt, 3)]
    v = {"acertada": ("v2", "La previa acertó en lo principal"), "parcial": ("v1", "La previa acertó a medias"),
         "errada": ("v0", "La previa no acertó")}.get(c.get("veredicto"), ("v1", ""))
    inner = (f"{f'<!--INT--><p class=\"verdict {v[0]}\"><b>{v[1]}</b></p><!--/INT-->' if v[1] else ''}"   # 20/12/2026: el veredicto habla de nosotros, solo en Interno
             f"{''.join(f'<p class=cf-t>{_re_bold(_enlaza_nombres(x, (r.home, r.away)))}</p>' for x in frases)}<button type='button' class='go-tab' data-go='cronica'>Leer la crónica completa →</button>")
    return f"<div class='cf'>{inner}</div>" if bare else f"<div class='panel plan'><h3>Cómo fue</h3>{inner}</div>"


FH_PIN = ("<svg class='fh-ic' viewBox='0 0 30 30' aria-hidden='true'><path d='M15 27s-8-8.5-8-14a8 8 0 0 1 16 0c0 5.5-8 14-8 14z'/>"
          "<circle cx='15' cy='13' r='3'/></svg>")
FH_BAL = "<svg class='fh-bal' viewBox='0 0 20 20' aria-hidden='true'><circle cx='10' cy='10' r='8.2'/><path d='M10 5.6l3.4 2.5-1.3 4h-4.2l-1.3-4z'/></svg>"


def _goles_cabecera(mid: str, home: str, away: str, score) -> tuple[list[str], list[str]]:
    """Quién marcó cada gol, para la cabecera: de la narración jugada a jugada (minuto, penalti, en propia puerta) y,
    si no la hay o no cuadra con el marcador, de las cifras de cada jugador (sin minuto)."""
    try:    # el añadido («90+1'») sale del resumen de ESPN, como en la línea del partido (20/12/2026)
        _gl = {n: [mn for mn, tp in v if tp == "g"] for n, v in (incidencias(mid).get("gol_l") or {}).items()}   # «lado|nombre»
    except Exception:
        _gl = {}

    def minuto(m, parte=None, quien=None, sd=None):
        k = int(float(m)) + 1
        tope = 45 if parte == 1 else 90
        if k >= tope and quien:        # el descuento llega como 45 o 90 justos: con el resumen se sabe el añadido
            kq = f"{sd}|{quien}" if f"{sd}|{quien}" in _gl else f"|{quien}"
            for i_, mn in enumerate(_gl.get(kq, [])):
                mm = re.match(r"(\d+)'?\s*\+\s*(\d+)", mn or "")
                if mm and int(mm.group(1)) == tope:
                    _gl[kq].pop(i_)
                    return f"{tope}+{mm.group(2)}'"
        return f"{min(k, tope)}'"
    def _key(mn):          # «45+2'» va antes que el 46'
        z = [int(q) for q in re.findall(r"\d+", mn.split("(")[0])]
        return z[0] + (0.01 * z[1] if len(z) > 1 else 0)
    try:
        sh = db.query("SELECT jugador, minuto, parte, side, situacion FROM pbp_shots WHERE match_id = ? AND resultado = 'gol'", (mid,))
        og = db.query("SELECT minuto, side FROM pbp_goals WHERE match_id = ? AND propia = 1", (mid,))
    except Exception:
        sh = og = None
    if sh is not None and og is not None and (len(sh[sh.side == "home"]) + len(og[og.side == "home"]), len(sh[sh.side == "away"]) + len(og[og.side == "away"])) == tuple(score):
        out = []
        for sd, t in (("home", home), ("away", away)):
            por: dict = {}
            for x in sh[sh.side == sd].sort_values("minuto").itertuples():
                por.setdefault(x.jugador, []).append(minuto(x.minuto, x.parte, x.jugador, sd) + (" (p.)" if x.situacion == "penalti" else ""))
            # el minuto no se separa del nombre al partir la línea en el móvil (10/12/2026)
            L = [(min(_key(m) for m in v), f"{jl(n, t)}{chr(160) if len(v) == 1 else ' '}<span class='nw'>{', '.join(e(m) for m in v)}</span>") for n, v in por.items()]
            L += [(float(x.minuto), f"En propia puerta\u00a0<span class='nw'>{e(minuto(x.minuto))}</span>") for x in og[og.side == sd].itertuples()]
            out.append([txt for _, txt in sorted(L, key=lambda z: z[0])])
        return out[0], out[1]
    try:
        ps = db.query("SELECT player, team, totalGoals FROM player_stats WHERE match_id = ?", (mid,))
        ps["totalGoals"] = pd.to_numeric(ps.totalGoals, errors="coerce").fillna(0)
        ps = ps[ps.totalGoals > 0].sort_values("totalGoals", ascending=False)
        col = lambda t: [jl(x.player, t) + (f"\u00a0<span class='nw'>×{int(x.totalGoals)}</span>" if x.totalGoals > 1 else "") for x in ps[ps.team == t].itertuples()]
        return col(home), col(away)
    except Exception:
        return [], []


def ficha_header(r, dia: str, *, hora: str = "", ko=None, score=None, estado: str = "", p=None, real: int | None = None,
                 note: str = "", before=None, hist: str = "") -> str:
    """Cabecera de la ficha del partido, formato «Estadio» (elegido el 10/12/2026 entre Estadio, Videomarcador y Cartel): la foto
    del estadio del local a lo ancho con el césped en el centro y el azul marino a los lados, los escudos grandes, la hora (con
    la cuenta atrás) o el marcador con quién marcó, y abajo el 1 X 2 en tres casillas y la tira del contexto. `hist` es el
    botón «Ver la previa en historias», que va sobre el borde ámbar."""
    from . import crests, fotos
    from .equipos import tslug
    home, away = r.home, r.away
    before = r.date if before is None else before

    def team(t, side, gl):
        chips, S = _form_chips(t, before, side)
        try:
            from . import entrenadores
            co = (entrenadores.cargar().get(t) or {}).get("entrenador")
            co = _nombre_ent(co) if co else co      # «García Pimienta», no «Francisco Javier García Pimienta»
        except Exception:
            co = None
        ahora_ = True
        if score is not None and co:      # partido jugado: el entrenador que tenía ese día (20/12/2026); si no se sabe, el de ahora
            try:
                from . import entrenadores_historial as _eh
                en_ = _eh.entrenador_en(t, r.date)
                if en_:
                    co, ahora_ = en_["nom"], en_["ahora"]
            except Exception:
                pass
        coach = (f"<small class='fh-co'>Entrenador: " + (f"<a class='en-a' href='#ent-{tslug(t)}'><b>{e(co)}</b></a>" if ahora_ else f"<b>{e(co)}</b>")
                 + "</small>") if co else ""
        # 13/12/2026: en un partido ya jugado, el puesto y los puntos son los de antes del partido; se dice
        ps = (f"<small class='fh-ps'><em>{S['pos']}.º</em> {S['pts']} pts{' antes del partido' if score is not None else ''}</small>"
              if S else "")
        gls = "<ul class='fh-gl'>" + "".join(f"<li>{FH_BAL}<span>{x}</span></li>" for x in gl) + "</ul>" if gl else ""
        return (f"<div class='fh-t {side}'>{crests.img(t, 96)}<div class='fh-tx'><a class='fh-n' href='#{tslug(t)}'><b>{nombres.doble(t)}</b></a>"
                f"{coach}{ps}<span class='fm' aria-label='Sus últimos cinco partidos'>{chips}</span>{gls}</div></div>")

    gh, ga = _goles_cabecera(r.match_id, home, away, score) if score is not None else ([], [])
    if score is not None:
        cen = (f"<div class='fh-c'><span class='fh-fin'>Final</span><div class='hsc'>{score[0]}<i>-</i>{score[1]}</div>"
               f"<small>{e(dia)}</small></div>")
    elif estado:
        cen = f"<div class='fh-c'><small>{e(dia)}</small><strong class='msc'>{e(estado)}</strong></div>"
    else:
        iso = ""
        if hora and ko is not None and ko is not pd.NaT:
            try:
                iso = f"{pd.Timestamp(ko).tz_convert('UTC'):%Y-%m-%dT%H:%M:%SZ}"
            except (TypeError, ValueError):
                iso = ""
        cd = f"<span class='fh-cd' data-ko='{iso}' hidden></span>" if iso else ""
        # «Dónde verlo y a qué hora» (c4, 18/12/2026): la hora de quien lo mira, si no está en la de España
        cd += f"<span class='fh-tz' data-ko='{iso}' hidden></span>" if iso else ""
        try:   # el canal, de la prensa: solo si lo dan dos medios distintos (futbol/tv.py)
            from . import tv as _tv
            _cs = _tv.canales(r.match_id)
        except Exception:
            _cs = []
        if _cs:
            cd += ("<span class='fh-tv'><svg viewBox='0 0 20 20' aria-hidden='true'><rect x='2' y='4' width='16' height='11' rx='2' fill='none' "
                   "stroke='currentColor' stroke-width='1.8'/><path d='M7 18h6' stroke='currentColor' stroke-width='1.8' stroke-linecap='round'/></svg>"
                   f"En TV <b>{e(' · '.join(_cs))}</b></span>")
        cen = (f"<div class='fh-c'><small>{e(dia)}</small><strong class='mvs'>{e(hora or 'VS')}</strong>{cd}"
               f"{'' if hora else '<small>Hora por confirmar</small>'}</div>")
    tiles = ""
    if p is not None and all(v == v for v in p):
        fav = None if real is not None else int(np.argmax(p))
        labs = [(crests.img(home, 22), nombres.corto(home)), ("", "Empate"), (crests.img(away, 22), nombres.corto(away))]
        tiles = ("<div class='fh-p3'>" + "".join(
            f"<div class='fh-p{' fav' if i == fav else ''}{' real' if i == real else ''}' style='--i:{i}'><span>{c}{e(l)}</span>"
            f"<b>{pct3(p)[i]}<small>%</small></b>{'<em>Resultado</em>' if i == real else ''}</div>" for i, (c, l) in enumerate(labs))
            + "</div>")
    try:
        it = _fx.tira_items(r)
    except Exception as ex:
        print(f"[aviso] contexto de la cabecera ({home}-{away}): {ex}")
        it = []
    if score is not None or estado:      # ya jugado: si no consta el árbitro, no está «por designar»
        it = [x for x in it if x[2] != _fx.ARB_PEND]
    if len(it) == 1 and it[0][2] == _fx.ARB_PEND:     # solo «árbitro por designar»: no dice nada
        it = []
    cx = ("<div class='fh-cx' aria-label='El contexto del partido'>" + "".join(
        f"<div style='--i:{i}'>{ic}<span>{(f'<b>{_arb.arb_a(b)}</b>' if s_ == 'árbitro' else f'<b>{e(b)}</b>') if b else ''}<small>{e(s_)}</small></span></div>" for i, (ic, b, s_) in enumerate(it))
        + "</div>") if it else ""
    nota = f"<p class='fh-nota'>{e(note)}</p>" if note and tiles else ""
    bot = f"<div class='fh-bot{' solo' if not (tiles and cx) else ''}'>{nota}{tiles}{cx}</div>" if (tiles or cx) else ""
    fn = fotos.variante(home, 1)[0] if fotos.load().get(home) else ""
    ph = (f"<div class='fh-ph ft' style=\"{fotos.estilo(fn, 3.4, 0.95)}--ft:url(fotos/{fn})\"></div>" if fn
          else f"<div class='fh-ph' style='--cc:{crests.color(home)}'></div>")
    md = f"Jornada {int(r.matchday)}" if r.matchday == r.matchday and r.matchday is not None else config.LEAGUE_SHORT
    st = stadium_name(home)
    lugar = f"<span class='fh-lu'>{FH_PIN}{e(st)}</span>" if st else ""
    return (f"<header class='fh{' fh-h' if hist else ''}'>{ph}<div class='fh-in'>"
            f"<div class='fh-top'><span class='fh-j'>{e(md)}</span>{_je.etiqueta(home, away)}{lugar}</div>"
            f"<div class='fh-row'>{team(home, 'h', gh)}{cen}{team(away, 'a', ga)}</div>{bot}</div>{hist}</header>")


def lineup_card(home: str, away: str, xi: dict, names: dict, formation: dict, title: str, uid: str, mid: str | None = None) -> str:
    """El estadio dibujado con los dos onces (vertical en el móvil). Con `mid` (partido jugado), las tarjetas, los goles
    y los cambios encima de cada jugador y la lista de cambios debajo (14/12/2026)."""
    from . import crests
    fm = formation or {}
    if xi and xi.get("home") and xi.get("away"):
        inc = incidencias(mid) if mid else None
        cap = f"{e(home)} {e(str(fm.get('home') or ''))} · {e(away)} {e(str(fm.get('away') or ''))}"
        body = (f"<div class='lu-h'>{lineup_stadium_svg(home, away, xi, names, fm, uid, inc)}</div>"
                f"<div class='lu-v'>{pitch_svg(_Names(names), xi, home, away, fm, tag='m' + uid, inc=inc)}</div>"
                f"<p class='lu-cap'>{cap}</p>{lu_cambios(home, away, inc)}")
    else:
        body = f"<div class='lu-h lu-only'>{stadium_svg(crests.color(home), uid)}</div><p class='lu-cap'>Alineaciones aún no disponibles.</p>"
    return f"<div class='panel lu-card'><h3>{e(title)}</h3>{body}</div>"


_XG_TIROS: dict = {}


def xg_tiros(r):
    """(xG local, xG visitante) del partido jugado calculados con sus tiros (los de la crónica y la lectura: «generó 2,2 goles
    esperados»). 21/12/2026: «El partido» daba 2,3 (el dato de la fuente) y la crónica, 2,2; ahora dan lo mismo. Sin tiros,
    el dato de la fuente."""
    g = lambda k: getattr(r, k, None)
    fb = (g("hxg"), g("axg"))
    try:
        if not _XG_TIROS:
            from . import lectura as _le
            T = _le.team_match_table()
            for x in T.itertuples():
                if x.xg == x.xg:
                    _XG_TIROS[(x.match_id, x.side)] = float(x.xg)
        h, a = _XG_TIROS.get((r.match_id, "home")), _XG_TIROS.get((r.match_id, "away"))
        if h is not None and a is not None:
            return h, a
    except Exception:
        pass
    return fb


def match_stats_html(r, bare: bool = False) -> str:
    """El partido en cifras: lo que hizo cada equipo, en barras enfrentadas."""
    g = lambda k: getattr(r, k, None)
    rows = [("Tiros", g("hs"), g("as_")), ("Tiros a puerta", g("hst"), g("ast")), ("Posesión %", g("hposs"), (100 - g("hposs")) if g("hposs") == g("hposs") and g("hposs") is not None else None),
            ("Córners", g("hc"), g("ac")), ("Faltas", g("hf"), g("af")),
            ("Tarjetas", (g("hy") or 0) + (g("hr") or 0) if g("hy") == g("hy") else None, (g("ay") or 0) + (g("ar") or 0) if g("ay") == g("ay") else None),
            ("Goles esperados (xG)", *xg_tiros(r))]
    out = []
    for lab, a, b in rows:
        if a is None or b is None or a != a or b != b:
            continue
        tot = (a + b) or 1
        fmt = (lambda v: f"{v:.1f}".replace(".", ",")) if "xG" in lab else (lambda v: f"{v:.0f}")
        out.append(f"<div class='cmp-r'><span class='va{' w' if a > b else ''}'>{fmt(a)}</span><span class='bars'><i class='ba' style='width:{100 * a / tot:.0f}%'></i>"
                   f"<i class='bb' style='width:{100 * b / tot:.0f}%'></i></span><span class='vb{' w' if b > a else ''}'>{fmt(b)}</span><small>{e(lab)}</small></div>")
    if bare:
        return "".join(out)
    return f"<div class='panel cmp' style='{cc_style(r.home, r.away)}'><h3>El partido en cifras</h3>{cmp_head(r.home, r.away)}{''.join(out)}</div>" if out else ""


_PARTICULAS = {"de", "del", "da", "dos", "di", "van", "von", "ter", "ten", "le", "la", "el", "al", "ben", "bin", "mac", "st."}


def lu_etiquetas(nombres_) -> dict:
    """Nombre corto de cada jugador para el campo: el apellido (con su partícula: «de Jong», «ter Stegen»); el nombre de
    pila si el apellido es «Júnior»; y la inicial delante cuando dos del partido comparten apellido («I. Williams»)."""
    def partes(n):
        ps = (n or "").split()
        if len(ps) < 2:
            return "", (n or "")
        if ps[-1].lower().rstrip(".") in ("júnior", "junior", "jr"):
            return "", ps[0]
        ap = ps[-1]
        if len(ps) > 2 and ps[-2].lower() in _PARTICULAS:
            ap = ps[-2] + " " + ap
        return ps[0], ap
    try:    # con las tildes que ya lleva el resto de la ficha («Sučić», no «Sucic»)
        _ac = mapa_acentos()
    except Exception:
        _ac = {}
    P = {n: partes(_ac.get(n, n)) for n in nombres_ if n}
    cuenta = {}
    for _, ap in P.values():
        cuenta[ap] = cuenta.get(ap, 0) + 1
    out = {}
    for n, (pila, ap) in P.items():
        lab = _ac.get(n, n) if len(_ac.get(n, n)) <= 9 else (f"{pila[0]}. {ap}" if pila and cuenta[ap] > 1 else ap)
        out[n] = lab if len(lab) <= 11 else lab[:10] + "."
    return out


def _ancho_lu(t: str) -> float:
    """Ancho aproximado de un nombre en el campo (letra de 15 px; 12,5 px en los de más de nueve letras)."""
    return len(t) * (7.0 if len(t) > 9 else 8.4)


def _sin_choques(P: list) -> None:
    """Nombres que se pisan en el campo («Dani OlmoRaphinha»): primero se acortan al apellido y, si aún chocan, el de
    abajo baja una línea (o sube por encima de la camiseta si no cabe)."""
    def choca(a, b):
        ya, yb = a["y"] + a["dy"], b["y"] + b["dy"]
        return abs(ya - yb) < 15 and abs(a["x"] - b["x"]) < (_ancho_lu(a["short"]) + _ancho_lu(b["short"])) / 2 + 6

    def apellido(q):
        ps = q["name"].split()
        if len(ps) >= 2 and q["short"] == q["name"]:
            ap = ps[-1] if ps[-2].lower() not in _PARTICULAS else " ".join(ps[-2:])
            q["short"] = ap if len(ap) <= 11 else ap[:10] + "."
    for _ in range(3):
        hubo = False
        for i, a in enumerate(P):
            for b in P[i + 1:]:
                if choca(a, b):
                    hubo = True
                    apellido(a); apellido(b)
                    if choca(a, b):
                        bajo = a if a["y"] >= b["y"] else b
                        bajo["dy"] = -26 if bajo["dy"] > 37 else bajo["dy"] + 16
        if not hubo:
            break


def lineup_stadium_svg(home: str, away: str, xi: dict, names: dict, formation: dict, uid: str, inc: dict | None = None) -> str:
    """El estadio dibujado con los dos onces encima: el local ataca hacia la derecha y el visitante hacia la izquierda."""
    from . import crests
    kh, ka = crests.kits_for(home, away)
    base = stadium_svg(crests.color(home), uid)
    k = 660 / 105
    x0, y0, W, H = 170, 300 - 34 * k, 660, 68 * k
    shirt = "M-9,-13 L-4,-14 Q0,-10 4,-14 L9,-13 L15,-5 L10.5,-1 L9,-4 L9,14 L-9,14 L-9,-4 L-10.5,-1 L-15,-5 Z"
    g = [_kit_defs(kh, ka, uid)]
    gk = dict(zip(("home", "away"), _gk_colors(kh, ka)))
    etq = lu_etiquetas([names.get(pid, "") for sd in ("home", "away") for pid, _ in xi.get(sd, [])])
    P = []
    for sd in ("home", "away"):
        lines = _lines(xi.get(sd, []), (formation or {}).get(sd))
        n = len(lines)
        def flat(pos):
            a = (pos or "").upper() if isinstance(pos, str) else ""
            if a in ("LB", "LWB", "LM", "LW", "LF"):
                return 0.0
            if a in ("RB", "RWB", "RM", "RW", "RF"):
                return 2.0
            return 0.6 if a.endswith("-L") else (1.4 if a.endswith("-R") else 1.0)
        for li, line in enumerate(lines):
            line = sorted(line, key=lambda p_: flat(p_[1]))
            frac = li / max(n - 1, 1)
            dx = 22 + frac * (W / 2 - 62)
            x = x0 + dx if sd == "home" else x0 + W - dx
            for j, (pid, pos) in enumerate(line):
                fy = (j + 1) / (len(line) + 1)
                y = y0 + H * (fy if sd == "home" else 1 - fy)
                name = names.get(pid, "") or ""
                fill_ = gk[sd] if (pos or "") == "G" else f"url(#lk-{sd}-{uid})"
                P.append({"pid": pid, "x": x, "y": y, "name": name, "short": etq.get(name, name), "fill": fill_, "dy": 37, "sd": sd})
    _sin_choques(P)
    for q in P:
        x, y, short = q["x"], q["y"], q["short"]
        g.append(f"<a href='#j/{_pid(q['pid'])}' class='lu-a'><g><title>{e(q['name'] + lu_titulo(q['name'], inc, q['sd']))} · ver su ficha</title><path d='{shirt}' transform='translate({x:.0f} {y:.0f}) scale(1.25)' fill='{q['fill']}' "
                 f"stroke='rgba(0,0,0,.55)' stroke-width='1'/>{lu_marcas(q['name'], x, y, inc, 1.25, q['sd'])}<text x='{x:.0f}' y='{y + q['dy']:.0f}' text-anchor='middle' class='lu-n{' sm' if len(short) > 9 else ''}'>{e(short)}</text></g></a>")
    # solo el césped (sin gradas): ocupa menos y los nombres se leen mejor
    # «meet»: si el campo se estira para igualar la columna de al lado, el césped sigue por fuera y no se recorta
    return (base.replace('viewBox="0 0 1000 600"', 'viewBox="146 66 708 468"').replace('preserveAspectRatio="xMidYMid slice"', 'preserveAspectRatio="xMidYMid meet"')
            .replace("</svg>", "".join(g) + "</svg>"))


class _Names:
    def __init__(self, d):
        self.name = d


def played_xi(mid: str):
    """Once inicial que jugó (actas de ESPN): jugadores con su posición, nombres y sistema."""
    try:
        ps = db.query("SELECT side, player_id, player, pos FROM player_stats WHERE match_id=? AND starter=1", (mid,))
        tb = db.query("SELECT side, formation FROM team_box WHERE match_id=?", (mid,))
    except Exception:
        return {}, {}, {}
    if ps.empty:
        return {}, {}, {}
    xi = {sd: [(r.player_id, r.pos) for r in ps[ps.side == sd].itertuples()] for sd in ("home", "away")}
    names = dict(zip(ps.player_id, ps.player))
    fm = {r.side: r.formation for r in tb.itertuples() if isinstance(r.formation, str)} if not tb.empty else {}
    return xi, names, fm


_NOTAS_MID: dict = {}


def _notas_full(mid: str) -> dict:
    """`notas_partido` de un partido jugado por su id, guardado para no repetir el cálculo (el once, la columna, la línea y
    las fichas de jugador lo piden)."""
    if mid not in _NOTAS_MID:
        try:
            m = db.query("SELECT * FROM matches WHERE match_id=?", (mid,))
            _NOTAS_MID[mid] = notas_partido(next(m.itertuples())) if len(m) else {}
        except Exception:
            _NOTAS_MID[mid] = {}
    return _NOTAS_MID[mid]


def _notas_mid(mid: str) -> dict:
    """{jugador: nota} de un partido jugado."""
    return {k: v["nota"] for k, v in _notas_full(mid).items()}


def notas_pid(mid: str) -> dict:
    """{id del jugador (texto): nota} de un partido jugado (W7: la nota media en la ficha del jugador)."""
    return {str(v["pid"]): v["nota"] for v in _notas_full(mid).values() if v.get("pid") == v.get("pid")}


def incidencias(mid: str) -> dict:
    """Cambios, tarjetas y goles de un partido jugado, del resumen de ESPN que ya guardamos (pedido por el usuario el
    14/12/2026: en el once, quién vio tarjeta y quién fue cambiado, y debajo los cambios). Por nombre del jugador.
    {"sub": [(minuto, lado, entra, sale)], "tj": {nombre: [("A"|"R", minuto)]}, "gol": {nombre: [(minuto, "g"|"pp")]},
     "sale": {nombre: minuto}}; vacío si no hay resumen."""
    import json as _json
    out = {"sub": [], "tj": {}, "gol": {}, "sale": {}, "ev": [],   # ev: todo en orden, con el lado (la línea del partido)
           "tj_l": {}, "gol_l": {}, "sale_l": {}}      # lo mismo por lado: clave «lado|nombre» (dos jugadores con el mismo nombre)
    out["nota"] = _notas_mid(mid)      # W7 (aprobado el 18/12/2026): la nota de cada jugador, en el once jugado
    try:
        ev = db.query("SELECT event_id FROM espn_events WHERE match_id=?", (mid,))
        if ev.empty:
            return out
        f = config.RAW_DIR / "espn_full" / f"sum_{ev.event_id.iloc[0]}.json"
        if not f.exists():
            return out
        d = _json.loads(f.read_text())
        lado = dict(db.query("SELECT player, side FROM player_stats WHERE match_id=?", (mid,)).itertuples(index=False))
    except Exception:
        return out
    try:
        eq = {c["team"]["displayName"]: c["homeAway"] for c in d["header"]["competitions"][0]["competitors"]}
    except (KeyError, IndexError, TypeError):
        eq = {}
    otro = {"home": "away", "away": "home"}
    for k in d.get("keyEvents") or []:
        t = ((k.get("type") or {}).get("text") or "")
        mn = ((k.get("clock") or {}).get("displayValue") or "").strip()
        ps = [((x or {}).get("athlete") or {}).get("displayName") or "" for x in (k.get("participants") or [])]
        if not ps or not ps[0]:
            continue
        # el lado sale del equipo del evento; el nombre solo es respaldo (dos jugadores con el mismo nombre)
        de_eq = eq.get(((k.get("team") or {}).get("displayName")) or "", "")
        de = de_eq or lado.get(ps[0]) or ""
        if t == "Substitution" and len(ps) >= 2:
            de = de_eq or lado.get(ps[0]) or lado.get(ps[1]) or ""
            out["sub"].append((mn, de, ps[0], ps[1]))
            out["sale"][ps[1]] = mn
            out["sale_l"][f"{de}|{ps[1]}"] = mn
            out["ev"].append({"min": mn, "tipo": "sub", "lado": de, "para": de, "quien": ps[0], "otro": ps[1]})
        elif t in ("Yellow Card", "Red Card"):
            doble = t == "Red Card" and any(c == "A" for c, _ in out["tj_l"].get(f"{de}|{ps[0]}", []))
            out["tj"].setdefault(ps[0], []).append(("A" if t.startswith("Yellow") else "R", mn))
            out["tj_l"].setdefault(f"{de}|{ps[0]}", []).append(("A" if t.startswith("Yellow") else "R", mn))
            out["ev"].append({"min": mn, "tipo": "R" if t == "Red Card" else "A", "lado": de, "para": de, "quien": ps[0], "doble": doble})
        elif t == "Own Goal":
            out["gol"].setdefault(ps[0], []).append((mn, "pp"))
            # en propia puerta el equipo del evento es el del beneficiado (así lo da ESPN): el autor es el otro lado
            ld = otro.get(de_eq) or lado.get(ps[0], "")
            out["gol_l"].setdefault(f"{ld}|{ps[0]}", []).append((mn, "pp"))
            out["ev"].append({"min": mn, "tipo": "pp", "lado": ld, "quien": ps[0], "para": otro.get(ld, "")})
        elif t.startswith("Goal") or t == "Penalty - Scored":
            out["gol"].setdefault(ps[0], []).append((mn, "g"))
            out["gol_l"].setdefault(f"{de}|{ps[0]}", []).append((mn, "g"))
            out["ev"].append({"min": mn, "tipo": "g", "lado": de, "para": de, "quien": ps[0], "pen": t.startswith("Penalty")})
    return out


def _min_n(m: str) -> int:
    """«45'+2'» → 47, para ordenar."""
    import re as _re
    n = [int(x) for x in _re.findall(r"\d+", m or "")]
    return sum(n[:2]) if n else 999


def inc_de(inc: dict, clave: str, lado: str, nombre: str, defecto=None):
    """Lo que `incidencias()` guarda de un jugador (`clave`: «tj», «gol» o «sale»), mirando su lado primero para que dos
    jugadores con el mismo nombre en los dos equipos no se mezclen. Sin lado, o sin las claves por lado (el formato de
    antes), por nombre."""
    d = inc.get(clave + "_l")
    if d is None or not lado:
        return (inc.get(clave) or {}).get(nombre, defecto)
    return d.get(f"{lado}|{nombre}", d.get(f"|{nombre}", defecto))


def lu_marcas(name: str, x: float, y: float, inc: dict | None, k: float = 1.0, lado: str = "") -> str:
    """Las marcas de un jugador en el campo dibujado: tarjeta arriba a la derecha de la camiseta, flecha roja con el minuto
    arriba a la izquierda si lo cambiaron y un balón abajo a la izquierda por cada gol."""
    if not inc:
        return ""
    g = []
    tj = inc_de(inc, "tj", lado, name) or []
    tipos = [t for t, _ in tj]
    if tipos:
        if "R" in tipos and "A" in tipos:      # segunda amarilla: la amarilla asoma detrás de la roja
            g.append(f"<rect x='{x + 8 * k:.1f}' y='{y - 15 * k:.1f}' width='{7 * k:.1f}' height='{10 * k:.1f}' rx='1.2' class='lu-ta'/>"
                     f"<rect x='{x + 11 * k:.1f}' y='{y - 12 * k:.1f}' width='{7 * k:.1f}' height='{10 * k:.1f}' rx='1.2' class='lu-tr'/>")
        else:
            g.append(f"<rect x='{x + 9 * k:.1f}' y='{y - 14 * k:.1f}' width='{7 * k:.1f}' height='{10 * k:.1f}' rx='1.2' class='{'lu-tr' if 'R' in tipos else 'lu-ta'}'/>")
    sale = inc_de(inc, "sale", lado, name)
    if sale:
        cx, cy = x - 14 * k, y - 11 * k
        g.append(f"<g class='lu-sb'><circle cx='{cx:.1f}' cy='{cy:.1f}' r='{6.5 * k:.1f}'/><path d='M{cx - 3 * k:.1f},{cy - 1.5 * k:.1f} "
                 f"L{cx:.1f},{cy + 2.5 * k:.1f} L{cx + 3 * k:.1f},{cy - 1.5 * k:.1f}'/></g>"
                 f"<text x='{cx - 8.5 * k:.1f}' y='{cy + 3.5 * k:.1f}' text-anchor='end' class='lu-mn'>{e(sale.replace(chr(39), '') + chr(39))}</text>")
    for i, (mn, tipo) in enumerate(inc_de(inc, "gol", lado, name) or []):
        cx, cy = x - 13 * k - i * 11 * k, y + 9 * k
        g.append(f"<g class='lu-gl{' pp' if tipo == 'pp' else ''}'><circle cx='{cx:.1f}' cy='{cy:.1f}' r='{5.6 * k:.1f}'/>"
                 f"<path d='M{cx:.1f},{cy - 2.6 * k:.1f} l{2.5 * k:.1f},{1.8 * k:.1f} l{-1 * k:.1f},{2.9 * k:.1f} h{-3 * k:.1f} l{-1 * k:.1f},{-2.9 * k:.1f} z'/></g>")
    nt = (inc.get("nota") or {}).get(name)
    if nt is not None:      # W7: la nota, en una pastilla abajo a la derecha (verde de 7 arriba, roja por debajo de 6)
        cx, cy = x + 15 * k, y + 8 * k
        cl = "hi" if nt >= 7 else ("lo" if nt < 6 else "md")
        g.append(f"<g class='lu-nt {cl}'><rect x='{cx - 8.5 * k:.1f}' y='{cy - 5 * k:.1f}' width='{17 * k:.1f}' height='{10 * k:.1f}' rx='{5 * k:.1f}'/>"
                 f"<text x='{cx:.1f}' y='{cy + 2.7 * k:.1f}' text-anchor='middle' style='font-size:{7.5 * k:.1f}px'>{f'{nt:.1f}'.replace('.', ',')}</text></g>")
    return "".join(g)


def lu_titulo(name: str, inc: dict | None, lado: str = "") -> str:
    """Lo que dice el aviso al pasar el ratón por un jugador: goles, tarjetas y cambio."""
    if not inc:
        return ""
    x = []
    for mn, tipo in inc_de(inc, "gol", lado, name) or []:
        x.append(f"gol en propia puerta ({mn})" if tipo == "pp" else f"gol ({mn})")
    for t, mn in inc_de(inc, "tj", lado, name) or []:
        x.append(f"{'amarilla' if t == 'A' else 'roja'} ({mn})")
    if inc_de(inc, "sale", lado, name):
        entra = next((s[2] for s in inc["sub"] if s[3] == name and (not lado or not s[1] or s[1] == lado)), "")
        x.append(f"cambiado en el {inc_de(inc, 'sale', lado, name)}" + (f" por {entra}" if entra else ""))
    nt = (inc.get("nota") or {}).get(name)
    if nt is not None:
        x.insert(0, f"nota {f'{nt:.1f}'.replace('.', ',')}")
    return (" · " + ", ".join(x)) if x else ""


def lu_cambios(home: str, away: str, inc: dict | None) -> str:
    """Debajo del campo, los cambios de cada equipo por orden (entra en verde, sale en rojo), con las tarjetas de los que entraron."""
    if not inc or not inc["sub"]:
        return ""
    from . import crests
    def tarj(n, sd):
        return "".join(f"<i class='lu-t{'r' if t == 'R' else 'a'}' title='{'Amarilla' if t == 'A' else 'Roja'} ({e(mn)})'></i>" for t, mn in inc_de(inc, "tj", sd, n) or [])
    def gol(n, sd):
        return "".join("<i class='lu-g' title='Gol'></i>" for _ in inc_de(inc, "gol", sd, n) or [])
    def nota(n):      # W7: la nota del que entró
        v = (inc.get("nota") or {}).get(n)
        return ("" if v is None else f"<i class='lu-nb {'hi' if v >= 7 else ('lo' if v < 6 else 'md')}' title='Nota'>{f'{v:.1f}'.replace('.', ',')}</i>")
    col = []
    for sd, eq in (("home", home), ("away", away)):
        fs = sorted((s for s in inc["sub"] if s[1] == sd), key=lambda s: _min_n(s[0]))
        if not fs:
            col.append("<div></div>")
            continue
        filas = "".join(f"<li data-at='{_min_n(mn)}'><b>{e(mn.replace(chr(39), ''))}'</b><span class='in'><em aria-label='Entra'>▲</em>{jl(en)}{gol(en, sd)}{tarj(en, sd)}{nota(en)}</span>"
                        f"<span class='out'><em aria-label='Sale'>▼</em>{jl(sa)}</span></li>" for mn, _, en, sa in fs)
        col.append(f"<div><h4>{crests.img(eq, 16)}{e(nombres.corto(eq))}</h4><ul>{filas}</ul></div>")
    return f"<div class='lu-cb'><h4 class='lu-cb-t'>Los cambios</h4><div class='lu-cb-c'>{''.join(col)}</div></div>"


MARCAS = ("Escudos de los clubes y logotipos de las competiciones: imágenes de ESPN; son marcas de sus titulares y aquí solo sirven "
          "para identificarlos. Proyecto independiente, sin relación con LaLiga, la RFEF, Liga F, Loterías y Apuestas del Estado ni los clubes.")


DYN_JS = r"""<script>
(() => {   // dinamismo común: barras que se llenan al aparecer, cifras que cuentan, botón «Arriba»
  const top = document.createElement("button");
  top.type = "button"; top.className = "lab-top"; top.setAttribute("aria-label", "Volver arriba"); top.textContent = "↑";
  top.addEventListener("click", () => window.scrollTo({top: 0, behavior: "smooth"}));
  document.body.appendChild(top);
  // 14/12/2026: en el móvil tapaba cifras y textos: allí solo sale al subir (al bajar se esconde)
  let lastY = scrollY; const movil = matchMedia("(max-width: 700px)");
  let ver = false;
  (window.__labSc = window.__labSc || []).push({pinta: (_, s) => { const y = s.y, on = y > 700 && (!movil.matches || y < lastY - 2);
    if (on !== ver) { ver = on; top.classList.toggle("on", on); } if (Math.abs(y - lastY) > 2) lastY = y; }});
  document.addEventListener("click", ev => {   // «Cómo llegan», móvil: «Sus últimos partidos» abre y cierra la lista (21/12/2026)
    const b = ev.target.closest(".es-ub"); if (!b) return;
    const on = b.getAttribute("aria-expanded") !== "true";
    b.setAttribute("aria-expanded", String(on)); b.closest(".es-t").classList.toggle("es-ub-on", on);
  });
  document.addEventListener("click", ev => {   // «Cómo llegan»: «Ver más» en los últimos partidos (18/12/2026)
    const b = ev.target.closest(".es-vm"); if (!b) return;
    const on = b.getAttribute("aria-expanded") !== "true", ul = b.previousElementSibling;
    b.setAttribute("aria-expanded", String(on)); b.textContent = on ? "Ver menos" : `Ver ${b.dataset.n} más`;
    ul.querySelectorAll("li.es-mas").forEach((li, i) => { li.hidden = !on; li.classList.remove("entra");
      if (on) { li.style.animationDelay = Math.min(i, 12) * 25 + "ms"; void li.offsetWidth; li.classList.add("entra"); } });
    if (!on) b.closest(".es-lw").scrollIntoView({block: "nearest"});
  });
  document.addEventListener("click", ev => {   // «Cómo llegan»: tocar 4G, 3E o 1P enseña esos partidos (opción A, 18/12/2026)
    const bt = ev.target.closest(".es-lt"); if (!bt || bt.tagName !== "BUTTON") return;
    const ps = bt.closest(".es-ps"), pop = ps && ps.querySelector(".es-pop"); if (!pop) return;
    const was = bt.getAttribute("aria-expanded") === "true";
    ps.querySelectorAll("button.es-lt").forEach(x => x.setAttribute("aria-expanded", "false"));
    if (was) { pop.hidden = true; return; }
    bt.setAttribute("aria-expanded", "true");
    const t = bt.dataset.k[0], L = bt.dataset.k[1];
    let n = 0;
    pop.querySelectorAll(".es-mt").forEach(a => { const ok = a.dataset.r === L && (t === "g" || a.dataset.v === t); a.hidden = !ok; n += ok; });
    pop.querySelector("h6").textContent = ({G: n === 1 ? "La victoria" : "Las victorias", E: n === 1 ? "El empate" : "Los empates", P: n === 1 ? "La derrota" : "Las derrotas"})[L]
      + ({g: " en la liga", c: " en casa", f: " fuera de casa"})[t];
    pop.classList.toggle("sv", t !== "g");
    pop.hidden = false;
    const r0 = ps.getBoundingClientRect(), r1 = bt.getBoundingClientRect();
    pop.style.setProperty("--x", Math.max(10, r1.left - r0.left + r1.width / 2 - 7) + "px");
    pop.classList.remove("entra"); void pop.offsetWidth; pop.classList.add("entra");
  });
  document.addEventListener("click", ev => {   // bajas plegadas debajo del Partido de la jornada (10/12/2026)
    const b = ev.target.closest(".st-pl-b"); if (!b) return;
    const d = document.getElementById(b.getAttribute("aria-controls")); if (!d) return;
    const on = b.getAttribute("aria-expanded") !== "true";
    b.setAttribute("aria-expanded", String(on)); d.hidden = !on;
    if (on) { d.classList.remove("entra"); void d.offsetWidth; d.classList.add("entra"); }
  });
  if (matchMedia("(prefers-reduced-motion: reduce)").matches || !("IntersectionObserver" in window)) return;
  const io = new IntersectionObserver(ents => ents.forEach(en => {
    if (!en.isIntersecting) return;
    const el = en.target; io.unobserve(el);
    if (el.dataset.w) {
      el.style.transition = "width .8s cubic-bezier(.22,.8,.24,1)";
      requestAnimationFrame(() => requestAnimationFrame(() => { el.style.width = el.dataset.w; }));
    } else if (el.dataset.n) {
      const fin = el.dataset.n, mil = fin.includes("."), [ent, dec = ""] = fin.replace(/\./g, "").split(","), tgt = parseFloat(ent + "." + (dec || "0")), d = dec.length;
      const suf = el.dataset.s || "", t0 = performance.now(), T = 700;
      const step = t => { const k = Math.min(1, (t - t0) / T), v = tgt * (1 - Math.pow(1 - k, 3));
        el.textContent = (d ? v.toFixed(d).replace(".", ",") : mil ? String(Math.round(v)).replace(/\B(?=(\d{3})+$)/g, ".") : Math.round(v)) + suf; if (k < 1) requestAnimationFrame(step); else el.textContent = fin + suf; };
      requestAnimationFrame(step);
    }
  }), {threshold: 0.2});
  const prepara = root => {   // en todo el documento al cargar y en cada ficha que se monta al abrirla (window.__secIni)
    root.querySelectorAll("i[style*='width'], span[style*='width']").forEach(el => {
      if (el.dataset.w || !/(^|;)\s*width:\s*[\d.]+%/.test(el.getAttribute("style") || "")) return;
      el.dataset.w = el.style.width; el.style.width = "0"; io.observe(el);
    });
    root.querySelectorAll(".stat .v, .qa-s b, .np-m b, .pk-p, .tl-b, .hdr, .mast-n b").forEach(el => {
      if (el.children.length || el.dataset.n) return;
      const m = (el.textContent || "").trim().match(/^(\d{1,3}(?:\.\d{3})+|\d{1,4}(?:,\d{1,2})?)(\s?%)?$/);
      if (!m || m[1] === "0") return;
      el.dataset.n = m[1]; el.dataset.s = m[2] || ""; io.observe(el);
    });
  };
  prepara(document); (window.__secIni = window.__secIni || []).push(prepara);
})();
</script>"""
DYN_JS += "<script>(() => {" + _cj.JS + "})();</script>"   # selector común de «Cómo juega cada uno» (delegación de eventos, un solo script)


def site_footer(fuentes: str) -> str:
    from . import legal as _legal
    """Pie común: fuentes de la página, marcas, créditos de fotos, juego responsable y aviso legal."""
    fc = fotos_credits()
    anexo = f"<p>{fuentes}</p>" + (f"<p>{fc}</p>" if fc else "")
    return ("<footer class='sitef'><p>Son estimaciones de probabilidad, no certezas. Solo mayores de 18 años: apuesta con "
            "responsabilidad y solo lo que puedas permitirte perder.</p>"
            f"{_legal.html_legal(MARCAS, anexo)}</footer>" + DYN_JS)   # 17/12/2026: aviso legal completo y puerta de +18


def fotos_credits() -> str:
    from . import fotos
    c = fotos.load()
    if not c:
        return ""
    def uno(t, v):
        fs = [v] + [o for _, o in sorted((v.get("otras") or {}).items())]
        vistos, out = set(), []
        for f in fs:   # un crédito por foto distinta (autor y licencia), con sus cambios si los hay
            k = f.get("url") or (f["autor"], f["lic"])   # una entrada por foto, con enlace al original y a la licencia
            if k not in vistos:
                vistos.add(k)
                lic = e(f['lic']).replace('.', '&#46;')
                if f.get("lic_url"):
                    lic = f"<a href='{e(f['lic_url'])}' target='_blank' rel='noopener license'>{lic}</a>"
                aut = f"<a href='{e(f['url'])}' target='_blank' rel='noopener'>{e(f['autor'])}</a>" if f.get("url") else e(f['autor'])
                out.append(f"{aut} ({lic}{', ' + e(f['cambios']) if f.get('cambios') else ''})")
        return f"{e(fotos.name(t) or t)}, " + " y ".join(out)
    return ("Fotos de estadios (Wikimedia Commons y Flickr), que se enseñan recortadas y con el color ajustado: "
            + "; ".join(uno(t, v) for t, v in sorted(c.items())) + ".")


def prob_strip(home: str, away: str, p) -> str:
    """Probabilidades del partido en una franja horizontal: barra 1-X-2 y las tres cifras a la misma altura."""
    lab = (nombres.corto(home), "Empate", nombres.corto(away))
    bar = "".join(f"<i class='{k}' style='flex:{v:.3f}'></i>" for k, v in zip(("h", "d", "a"), p))
    txt = "".join(f"<span class='{k}'><b>{q} %</b><small>{e(t)}</small></span>" for k, q, t in zip(("h", "d", "a"), pct3(p), lab))
    return f"<div class='ph-pr'><div class='ph-bar'>{bar}</div><div class='ph-pl'>{txt}</div></div>"


def photo_hero(home: str, away: str, label: str, when: str, mid: str, lh: str, la: str, side: str = "", attrs: str = "",
               link: bool = False, big: bool = False, probs=None) -> str:
    """Cabecera de partido sobre la foto real del estadio del local (o el color de su equipación si no hay foto)."""
    from . import crests, fotos
    cred = fotos.load().get(home)
    kb = crests.kit(home)[0]
    fn = fotos.variante(home, 1)[0] if cred else ""
    # la foto va en su propia capa (::before) con el encuadre de `encuadres.json`; el velo oscuro, en ::after
    bg = (f"{fotos.estilo(fn, 2.4 if big else 3.0, 1.2)}--ft:url(fotos/{fn})" if fn
          else f"background:linear-gradient(135deg,{crests.color(home)},#0e1a26 75%)")
    st = fotos.name(home)
    img = (f"<div class='ph-img{' ft' if fn else ''}' style=\"{bg}\"><div class='ph-ov'>"
           f"<div class='ph-lab'><span>{e(label)}</span><span>{e(when)}</span></div>"
           f"<div class='ph-t'>{crests.img(home, 76)}<b>{nombres.doble(home)}</b>{f'<em>{lh}</em>' if lh else ''}</div>"
           f"<div class='ph-mid'>{mid}</div>"
           f"<div class='ph-t'>{crests.img(away, 76)}<b>{nombres.doble(away)}</b>{f'<em>{la}</em>' if la else ''}</div>"
           f"{prob_strip(home, away, probs) if probs is not None else ''}</div>"
           f"{f'<span class=ph-st>{e(st)}</span>' if st and cred else ''}</div>")
    return (f"<div class='ph-hero{' lnk' if link else ''}{' big' if big else ''}{' noside' if not side else ''}'{attrs}>{img}"
            + (f"<aside class='ph-side'>{side}</aside>" if side else "") + "</div>")


def best_bet(match_ids: list) -> dict | None:
    """La apuesta de la jornada: la más probable de las «recomendadas» de los partidos por jugar."""
    res = RES_REF.get("res") or {}
    cands = [r for mid in set(match_ids) for r in recomendadas(mid, res) if r["tipo"] == "La recomendada"]
    if not cands:
        return None
    x = max(cands, key=lambda r: r["prob"])
    l = x["legs"][0]
    t = res["target"].set_index("match_id")
    h, a = t.loc[l["match_id"], "home"], t.loc[l["match_id"], "away"]
    cm = res["catalog"][res["catalog"].match_id == l["match_id"]] if res.get("catalog") is not None else None
    return {"mid": l["match_id"], "home": h, "away": a, "label": _sel_text(l["market"], l["outcome"], h, a), "prob": x["prob"],
            "fair": x["fair"], "odds": x["odds"], "real": x["real"], "value": x["odds"] >= x["fair"], "sid": slug(l["match_id"]),
            "porque": _porque_apuesta(l["market"], l["outcome"], h, a, cm), "nivel": nivel_p(x["prob"])}


_re_hcp = re.compile(r"HCP_([LV])([+-])(\d)\.5$")


def _porque_apuesta(market: str, outcome: str, h: str, a: str, cm) -> str:
    """Una frase corta con el motivo de la apuesta de la jornada (el usuario no quiere más explicación, 6/12/2026)."""
    if cm is None or not len(cm):
        return ""
    d = {(m, o): v for m, o, v in zip(cm.market, cm.outcome, cm.prob)}
    p1, px, p2 = (float(d.get(("1X2", k), np.nan)) for k in ("1", "X", "2"))
    El = lambda t: nombres.el(t, True)
    Al = lambda t: (lambda x: x[:1].upper() + x[1:])(nombres.al(t))
    fam = market.split("_")[0] if not market.startswith(("L_TOT", "V_TOT", "TOT")) else "TOT"
    if market in ("1X2", "DOBLE", "DNB", "MARGEN") or fam in ("HCP", "GANA", "WTN", "CS"):
        if p1 != p1:
            return ""
        fav, pf = (h, p1) if p1 >= p2 else (a, p2)
        # si la apuesta va con el que no es favorito (hándicap a favor o doble oportunidad), el motivo habla de él:
        # «El Sevilla gana en el 65 %» debajo de «Hándicap Málaga +1,5» parecía decir lo contrario
        otro = a if fav == h else h
        from .porque import _cada
        ok = lambda v: v is not None and v == v
        mm = _re_hcp.match(market)
        if mm:      # lo que tiene que pasar para ganar el hándicap, dicho como lo diría una casa
            lado, sg, n = mm.group(1), mm.group(2), int(mm.group(3))
            if outcome == "no":     # «Racing +1,5: No» es lo mismo que el rival a -1,5
                lado, sg = ("V" if lado == "L" else "L"), ("-" if sg == "+" else "+")
            eq = h if lado == "L" else a
            goles = lambda k: "un gol" if k == 1 else f"{_nl(k)} goles"
            que = (f"{El(eq)} gana por {_nl(n + 1)} o más goles" if sg == "-" else
                   f"{El(eq)} no pierde por más de {goles(n)}")
            pp = d.get((market, outcome))
            return f"{que} {_cada(float(pp))}." if ok(pp) else f"{que}."
        if market == "1X2":
            if outcome == "X":
                return f"El empate sale {_cada(px)}." if px == px else ""
            k, t = (p1, h) if outcome == "1" else (p2, a)
            return f"{El(t)} gana {_cada(k)}."
        if market == "DNB":
            t, pw, pl = (h, p1, p2) if outcome == "1" else (a, p2, p1)
            if pw >= pl:
                return f"{El(t)} gana más de lo que pierde: si empatan, se devuelve."
            return f"{El(t)} no pierde {_cada(1 - pl)} y el empate se devuelve."
        if market == "DOBLE" and ((outcome == "1X" and otro == h) or (outcome == "X2" and otro == a)):
            return f"{Al(otro)} le vale el empate."
        if market == "DOBLE" and outcome == "12" and px == px:     # gana si no hay empate: el motivo es el empate
            return f"Hay ganador {_cada(1 - px)}."
        if market == "DOBLE" and outcome in ("1X", "X2"):      # la apuesta es el favorito o empate: se cuenta lo que cubre
            pd_ = d.get(("DOBLE", outcome))
            pd_ = float(pd_) if ok(pd_) else (p1 + px if outcome == "1X" else p2 + px)
            if pd_ == pd_:
                return f"{El(h if outcome == '1X' else a)} gana o empata {_cada(pd_)}."
        return ""
    z = cm[cm.market.isin(["L_TOT0.5", "V_TOT0.5"]) & (cm.outcome == "menos")].set_index("market")
    col = "prob_raw" if "prob_raw" in cm.columns else "prob"
    if fam in ("TOT", "BTTS", "H1", "H2", "EXACTOS", "PAR") and {"L_TOT0.5", "V_TOT0.5"} <= set(z.index):
        lh, la = (-np.log(max(float(z.loc[k, col]), 1e-9)) for k in ("L_TOT0.5", "V_TOT0.5"))
        return f"Se esperan {lh + la:.1f} goles.".replace(".", ",", 1)
    # Segunda no guarda los goles de cada equipo; la portería a cero del otro dice lo mismo (CS_V «sí» = el local no marca)
    w = cm[cm.market.isin(["CS_L", "CS_V"]) & (cm.outcome == "sí")].set_index("market")
    if fam in ("TOT", "BTTS", "H1", "H2", "EXACTOS", "PAR") and {"CS_L", "CS_V"} <= set(w.index):
        lh, la = (-np.log(max(float(w.loc[k, col]), 1e-9)) for k in ("CS_V", "CS_L"))
        return f"Se esperan {lh + la:.1f} goles.".replace(".", ",", 1)
    return ""


_re_est = re.compile(r"(TP|TI|FJ|PA|C|T)_(TOT|L|V|1X2)")
_EST = {"C": ("córners", "hc", "ac"), "T": ("tarjetas", "hcards", "acards"), "TP": ("tiros a puerta", "hst", "ast"),
        "TI": ("tiros", "hs", "as"), "FJ": ("fueras de juego", "hoff", "aoff"), "PA": ("paradas", "hsav", "asav")}


def _porque_leg(m: str, o: str, h: str, a: str, P: dict, R: dict, E: dict) -> str:
    """Por qué de una selección, en una o dos frases con las cifras del modelo (ver _porque_rec)."""
    El, el, del_ = (lambda t: nombres.el(t, True)), nombres.el, nombres.del_
    n = lambda p: f"{round(100 * p)}"
    d1 = lambda x: re.sub(r",0$", "", f"{x:.1f}".replace(".", ","))     # «3 del Madrid», no «3,0»
    p1, px, p2 = (P.get(("1X2", k)) for k in ("1", "X", "2"))
    try:
        lh, la = (-np.log(max(R[(k, "menos")], 1e-9)) for k in ("L_TOT0.5", "V_TOT0.5"))
    except KeyError:
        lh = la = None
    if lh is not None:      # el total, suma de las dos cifras ya redondeadas: «1,3 y 1,3» no puede dar «2,5»
        lh, la = round(lh, 1), round(la, 1)
    goles = (f"Esperamos {d1(lh + la)} goles: {d1(lh)} {del_(h)} y {d1(la)} {del_(a)}." if lh is not None else "")
    cero = lambda t: P.get(("L_TOT0.5" if t == h else "V_TOT0.5", "menos"))
    res1x2 = (lambda t: f"{El(t)} gana {n(p1 if t == h else p2)} de cada 100, empata {n(px)} y pierde "
                        f"{n(p2 if t == h else p1)}.") if None not in (p1, px, p2) else (lambda t: "")
    if m == "1X2":
        return f"Sale empate en {n(px)} de cada 100; {el(h)} gana {n(p1)} y {el(a)}, {n(p2)}." if o == "X" and px else res1x2(h if o == "1" else a)
    if m == "DOBLE":
        if o == "12":
            return f"Solo acaba en empate {n(px)} de cada 100 veces." if px else ""
        return res1x2(h if o == "1X" else a)
    if m == "DNB":
        if None in (p1, p2):
            return ""
        t, pt = (h, p1) if o == "1" else (a, p2)
        return f"Si empatan, se devuelve el dinero. Sin contar el empate, {el(t)} gana {n(pt / (p1 + p2))} de cada 100."
    mm = _re_hcp.match(m)
    if mm:
        eq = h if mm.group(1) == "L" else a
        rival = a if eq == h else h
        k = int(mm.group(3))
        num = ("un gol", "dos goles", "tres goles", "cuatro goles")
        num_ = ("uno", "dos", "tres", "cuatro", "cinco")
        if (mm.group(2), o) in (("+", "sí"), ("-", "no")):      # protege a un equipo: le vale perder por k
            prot = eq if mm.group(2) == "+" else rival
            otro = rival if prot == eq else eq
            return (f"{(lambda x: x[:1].upper() + x[1:])(nombres.al(prot))} le vale perder por {num[min(k, 4) - 1]}: "
                    f"la apuesta solo se pierde si {el(otro)} gana por {num_[k]} o más.")
        tiene = eq if mm.group(2) == "-" else rival            # un equipo tiene que ganar por k + 1
        return f"{El(tiene)} tiene que ganar por {num_[k]} o más. {goles}".strip()
    if m.startswith(("TOT", "EXACTOS", "PAR", "MARGEN", "MARCADOR", "PG")) or m in ("ROJA",):
        return goles if not m.startswith("ROJA") else ""
    if m.startswith(("H1_TOT", "H2_TOT", "BTTS_H")):
        parte = "segunda" if m.startswith("H2") or m.endswith("H2") else "primera"
        z = R.get(("H1_TOT0.5" if parte == "primera" else "H2_TOT0.5", "menos"))
        return f"En la {parte} parte esperamos {d1(-np.log(max(z, 1e-9)))} goles entre los dos." if z else goles
    if m.startswith(("L_TOT", "V_TOT", "CS_")):
        t = h if m[0] == "L" or m == "CS_V" else a
        lt = lh if t == h else la
        c0 = cero(t)
        return (f"Esperamos {d1(lt)} goles {del_(t)}" + (f"; se queda sin marcar en {n(c0)} de cada 100." if c0 else ".")) if lt is not None else ""
    if m == "BTTS":
        ch, ca = cero(h), cero(a)
        if ch is None or ca is None:
            return goles
        if o == "sí":
            return f"Los dos tienen gol: {el(h)} se queda a cero en {n(ch)} de cada 100 y {el(a)}, en {n(ca)}."
        return f"Basta con que uno no marque: {el(h)} se queda a cero en {n(ch)} de cada 100 y {el(a)}, en {n(ca)}."
    if m.startswith("WTN_"):
        t = h if m.endswith("L") else a
        c0 = cero(a if t == h else h)
        return res1x2(t) + (f" {El(a if t == h else h)} se queda sin marcar en {n(c0)} de cada 100." if c0 else "")
    if m in mk.BY_KEY and mk.BY_KEY[m].group == "Crear apuesta":
        r_ = res1x2(h) if m.startswith(("1_", "1X_")) else res1x2(a) if m.startswith(("2_", "X2_")) else ""
        return f"{r_} {goles}".strip()
    if m.startswith("POS_L") and "hposs" in E:
        return f"Esperamos que {el(h)} tenga el balón un {round(float(E['hposs']))} % del tiempo."
    if m.startswith("F_TOT") and "fouls" in E:
        return f"Esperamos {d1(float(E['fouls']))} faltas entre los dos."
    me = _re_est.match(m)
    if me and me.group(1) in _EST:
        lbl, kh, ka = _EST[me.group(1)]
        if kh not in E or ka not in E:
            return ""
        eh, ea = float(E[kh]), float(E[ka])
        if me.group(2) == "L":
            return f"Esperamos {d1(eh)} {lbl} {del_(h)}."
        if me.group(2) == "V":
            return f"Esperamos {d1(ea)} {lbl} {del_(a)}."
        return f"Esperamos {d1(eh + ea)} {lbl}: {d1(eh)} {del_(h)} y {d1(ea)} {del_(a)}."
    return ""


_NL = ("ninguno", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve")


def _nl(k: int, fem: bool = False) -> str:
    """Del uno al nueve en letra (regla de la casa); del diez en adelante, en cifra."""
    k = int(k)
    if 0 <= k <= 9:
        w = _NL[k]
        return ("ninguna" if k == 0 else "una" if k == 1 else w) if fem else ("un" if k == 1 else w)
    return str(k)


def _gl(x: float) -> str:
    return "gol" if round(float(x), 1) == 1 else "goles"


def _pulir_dato(t: str) -> str | None:
    """Arreglos de lengua en las frases de «Esta temporada»: «uno de», «los ocho» en vez de «ocho de ocho», negación con cero."""
    t = re.sub(r"\b([Uu])n de\b", r"\1no de", t)
    t = re.sub(r"\buno de (\w+) veces", r"una de \1 veces", t)
    t = re.sub(r"\ben (\w+) de (los|sus) \1 ", r"en \2 \1 ", t)
    t = re.sub(r"(:|y) (\w+) de \2 (veces|fuera)", lambda mm: f"{mm.group(1)} las {mm.group(2)} {mm.group(3)}"
               if mm.group(3) == "veces" else f"{mm.group(1)} las {mm.group(2)} veces fuera", t)
    mm = re.match(r"(.+?) ha (.+?) en ninguno de (sus .+)$", t)
    if mm:
        return f"{mm.group(1)} no ha {mm.group(2)} en ninguno de {mm.group(3)}"
    if re.search(r"\bninguno de\b|\bninguna de\b", t):
        return None                                   # frase de dos partes con un cero: mejor no decirla que decirla mal
    return t


def _datos_leg(m: str, o: str, h: str, a: str, mid: str) -> list[str]:
    return [y for y in (_pulir_dato(x) for x in _datos_leg0(m, o, h, a, mid)) if y]


def _datos_leg0(m: str, o: str, h: str, a: str, mid: str) -> list[str]:
    """Lo que ha pasado esta temporada detrás de una selección (pedido el 19/12/2026: «dar un poco más de detalle de por
    qué recomendamos eso, que se vea que realmente hay un análisis detrás, sin que suene súper IA»). Datos de los
    partidos de Liga ya jugados antes de este: cómo le va a cada uno en casa o fuera, cuántas veces ha pasado lo que se
    recomienda en sus partidos, sus medias y el cara a cara. Frases cortas, una idea y una o dos cifras por frase."""
    M = MATCHES_REF.get("m")
    if M is None:
        return []
    x = M[M.match_id == mid]
    if x.empty:
        return []
    fecha, temp_ = x.iloc[0].date, x.iloc[0].season
    J = M[M.played.astype(bool) & (M.date < fecha)]
    T = J[J.season == temp_]
    C, F = T[T.home == h], T[T.away == a]          # el local en casa y el visitante fuera
    El, el, del_ = (lambda t: nombres.el(t, True)), nombres.el, nombres.del_
    d1 = lambda v: re.sub(r",0$", "", f"{v:.1f}".replace(".", ","))
    ln = lambda v: f"{v:g}".replace(".", ",")
    out: list[str] = []
    if len(C) < 3 or len(F) < 3:       # con dos partidos no se puede decir nada que se sostenga
        return out

    def balance(t, X, casa):
        gf, gc = (X.fthg, X.ftag) if casa else (X.ftag, X.fthg)
        g, e_, p_ = int((gf > gc).sum()), int((gf == gc).sum()), int((gf < gc).sum())
        def c(k, sg, pl, fem):
            if k == 0:
                return None
            return f"{_nl(k, fem)} {sg if k == 1 else pl}"
        trozos = [x for x in (c(g, 'victoria', 'victorias', True), c(e_, 'empate', 'empates', False),
                              c(p_, 'derrota', 'derrotas', True)) if x]
        lista = trozos[0] if len(trozos) == 1 else ", ".join(trozos[:-1]) + " y " + trozos[-1]
        sin = [w for k, w in ((g, "ganar"), (p_, "perder")) if k == 0]
        cola = f", sin {sin[0]}" if len(sin) == 1 else ""
        return f"{El(t)} {'en casa' if casa else 'fuera'} lleva {lista}{cola}."

    def forma(t):
        X = T[(T.home == t) | (T.away == t)].tail(5)
        if len(X) < 5:
            return ""
        gf = np.where(X.home == t, X.fthg, X.ftag); gc = np.where(X.home == t, X.ftag, X.fthg)
        g, p_ = int((gf > gc).sum()), int((gf < gc).sum())
        if g >= 4:
            return f"{El(t)} ha ganado {_nl(g)} de sus cinco últimos partidos de Liga."
        if p_ == 0:
            return f"{El(t)} no pierde desde hace cinco jornadas."
        if g == 0:
            return f"{El(t)} no gana desde hace cinco jornadas."
        if p_ >= 3:
            return f"{El(t)} ha perdido {_nl(p_)} de sus cinco últimos partidos de Liga."
        return ""

    def cara():
        X = J[((J.home == h) & (J.away == a)) | ((J.home == a) & (J.away == h))].tail(3)
        if len(X) < 2:
            return None
        sc = [f"{int(r.fthg)}-{int(r.ftag)} en el campo {del_(r.home)}" for r in X.itertuples()][::-1]
        return X, (f"Los {_nl(len(X))} últimos cara a cara en Liga: " + ", ".join(sc[:-1]) + f" y {sc[-1]}.")

    def tot(X):
        return X.fthg + X.ftag

    mt = re.match(r"(H1_|H2_)?TOT(\d+\.5)$", m)
    if mt and not mt.group(1):                       # goles del partido
        L = float(mt.group(2))
        mas = o == "más"
        k1, k2 = int((tot(C) > L).sum()), int((tot(F) > L).sum())
        if not mas:
            k1, k2 = len(C) - k1, len(F) - k2
        verbo = f"más de {ln(L)} goles" if mas else f"menos de {ln(L)} goles"
        out.append(f"Hubo {verbo} en {_nl(k1)} de los {_nl(len(C))} partidos {del_(h)} en casa y en {_nl(k2)} de los {_nl(len(F))} {del_(a)} fuera.")
        if mas:
            out.append(f"{El(h)} marca {d1(C.fthg.mean())} {_gl(C.fthg.mean())} por partido en casa; {el(a)} encaja {d1(F.fthg.mean())} cuando sale.")
        else:
            out.append(f"{El(h)} encaja {d1(C.ftag.mean())} {_gl(C.ftag.mean())} por partido en casa y {el(a)} marca {d1(F.ftag.mean())} fuera.")
        cc = cara()
        if cc:
            out.append(cc[1])
        return out
    if mt and mt.group(1):                           # goles de una parte
        L = float(mt.group(2))
        if mt.group(1) == "H1_":
            g1, g2 = (C.hthg + C.htag), (F.hthg + F.htag)
            parte = "en la primera parte"
        else:
            g1, g2 = tot(C) - (C.hthg + C.htag), tot(F) - (F.hthg + F.htag)
            parte = "en la segunda parte"
        k1, k2 = int((g1 > L).sum()), int((g2 > L).sum())
        if o != "más":
            k1, k2 = len(C) - k1, len(F) - k2
        out.append(f"{'Más' if o == 'más' else 'Menos'} de {ln(L)} goles {parte}: {_nl(k1)} de {_nl(len(C))} veces en casa {del_(h)} "
                   f"y {_nl(k2)} de {_nl(len(F))} fuera {del_(a)}.")
        return out
    if m == "BTTS":
        k1 = int(((C.fthg > 0) & (C.ftag > 0)).sum()); k2 = int(((F.fthg > 0) & (F.ftag > 0)).sum())
        if o == "sí":
            out.append(f"Marcaron los dos en {_nl(k1)} de los {_nl(len(C))} partidos {del_(h)} en casa y en {_nl(k2)} de los {_nl(len(F))} {del_(a)} fuera.")
            out.append(f"{El(h)} solo se ha quedado sin marcar en casa {_nl(int((C.fthg == 0).sum()), True)} "
                       f"{'vez' if int((C.fthg == 0).sum()) == 1 else 'veces'}; {el(a)}, fuera, {_nl(int((F.ftag == 0).sum()), True)}.")
        else:
            out.append(f"Alguno se quedó a cero en {_nl(len(C) - k1)} de los {_nl(len(C))} partidos {del_(h)} en casa y en "
                       f"{_nl(len(F) - k2)} de los {_nl(len(F))} {del_(a)} fuera.")
        cc = cara()
        if cc:
            out.append(cc[1])
        return out
    ml = re.match(r"([LV])_TOT(\d+\.5)$", m)
    if ml:
        L = float(ml.group(2))
        t, X, casa = (h, C, True) if ml.group(1) == "L" else (a, F, False)
        rv, Y = (a, F) if casa else (h, C)
        gf = X.fthg if casa else X.ftag
        gc_r = Y.fthg if casa else Y.ftag            # lo que encaja el rival: el visitante fuera (goles del local) o el local en casa
        k = int((gf > L).sum()) if o == "más" else int((gf < L).sum())
        out.append(f"{El(t)} ha marcado {'más' if o == 'más' else 'menos'} de {ln(L)} goles en {_nl(k)} de sus {_nl(len(X))} partidos "
                   f"{'en casa' if casa else 'fuera'}, con {d1(gf.mean())} de media.")
        out.append(f"{El(rv)} encaja {d1(gc_r.mean())} por partido {'fuera' if casa else 'en casa'}.")
        return out
    if m in ("CS_L", "CS_V"):
        t, X, casa = (h, C, True) if m == "CS_L" else (a, F, False)
        gc = X.ftag if casa else X.fthg
        k = int((gc == 0).sum())
        out.append(f"{El(t)} ha dejado la portería a cero en {_nl(k)} de sus {_nl(len(X))} partidos {'en casa' if casa else 'fuera'}.")
        rv, Y = (a, F) if casa else (h, C)
        gr = Y.ftag if casa else Y.fthg
        out.append(f"{El(rv)} se ha quedado sin marcar {_nl(int((gr == 0).sum()), True)} "
                   f"{'vez' if int((gr == 0).sum()) == 1 else 'veces'} {'fuera' if casa else 'en casa'}.")
        return out
    mh = _re_hcp.match(m)
    if mh:
        eq = h if mh.group(1) == "L" else a
        k = int(mh.group(3))
        prot = None
        if (mh.group(2), o) in (("+", "sí"), ("-", "no")):
            prot = eq if mh.group(2) == "+" else (a if eq == h else h)
        tiene = None if prot else (eq if mh.group(2) == "-" else (a if eq == h else h))
        if tiene:
            X, casa = (C, True) if tiene == h else (F, False)
            dif = (X.fthg - X.ftag) if casa else (X.ftag - X.fthg)
            n_ = int((dif >= k + 1).sum())
            out.append(f"{El(tiene)} ha ganado por {_nl(k + 1)} o más goles {_nl(n_, True)} {'vez' if n_ == 1 else 'veces'} "
                       f"en sus {_nl(len(X))} partidos {'en casa' if casa else 'fuera'}.")
            out.append(balance(tiene, X, casa))
        else:
            X, casa = (C, True) if prot == h else (F, False)
            dif = (X.ftag - X.fthg) if casa else (X.fthg - X.ftag)
            n_ = int((dif >= k + 1).sum())
            out.append(f"{El(prot)} solo ha perdido por {_nl(k + 1)} o más goles {_nl(n_, True)} {'vez' if n_ == 1 else 'veces'} "
                       f"en sus {_nl(len(X))} partidos {'en casa' if casa else 'fuera'}.")
            out.append(balance(prot, X, casa))
        return [f for f in out if f]
    lado = None
    if m in ("1X2", "DNB"):
        lado = {"1": h, "2": a}.get(o)
    elif m == "DOBLE":
        lado = {"1X": h, "X2": a}.get(o)
    elif m.startswith("WTN_"):
        lado = h if m.endswith("L") else a
    elif m in mk.BY_KEY and mk.BY_KEY[m].group == "Crear apuesta":
        lado = h if m.startswith(("1_", "1X_")) else a if m.startswith(("2_", "X2_")) else None
    if m == "1X2" and o == "X":
        e1 = int((C.fthg == C.ftag).sum()); e2 = int((F.fthg == F.ftag).sum())
        out.append(f"{El(h)} ha empatado {_nl(e1)} de sus {_nl(len(C))} partidos en casa y {el(a)}, {_nl(e2)} de sus {_nl(len(F))} fuera.")
        cc = cara()
        if cc:
            out.append(cc[1])
        return out
    if lado:
        rv = a if lado == h else h
        out.append(balance(lado, C if lado == h else F, lado == h))
        out.append(balance(rv, F if lado == h else C, lado != h))
        fo = forma(lado) or forma(rv)
        if fo:
            out.append(fo)
        if m.startswith(("1_Y_MAS", "2_Y_MAS", "1X_Y_MAS", "X2_Y_MAS", "1_Y_MENOS", "2_Y_MENOS", "1X_Y_MENOS", "X2_Y_MENOS")):
            mm_ = re.search(r"(MAS|MENOS)(\d)(\d)$", m)
            if mm_:
                L = float(f"{mm_.group(2)}.{mm_.group(3)}")
                X = C if lado == h else F
                kk = int((tot(X) > L).sum()) if mm_.group(1) == "MAS" else int((tot(X) < L).sum())
                out.append(f"En {_nl(kk)} de esos {_nl(len(X))} partidos {del_(lado)} {'en casa' if lado == h else 'fuera'} hubo "
                           f"{'más' if mm_.group(1) == 'MAS' else 'menos'} de {ln(L)} goles.")
        return [f for f in out if f]
    me = _re_est.match(m)
    if me:
        cols = {"C": ("hc", "ac", "córners"), "T": (None, None, "tarjetas"), "TP": ("hst", "ast", "tiros a puerta"),
                "TI": ("hs", "as_", "tiros"), "FJ": ("hoff", "aoff", "fueras de juego"), "PA": ("hsav", "asav", "paradas")}
        kh, ka, lbl = cols.get(me.group(1), (None, None, ""))
        def serie(X, lado_):
            if me.group(1) == "T":
                return (X.hy.fillna(0) + X.hr.fillna(0)) if lado_ == "h" else (X.ay.fillna(0) + X.ar.fillna(0))
            return X[kh] if lado_ == "h" else X[ka]
        Cv, Fv = C.dropna(subset=[c for c in (kh, ka) if c]), F.dropna(subset=[c for c in (kh, ka) if c])
        if len(Cv) < 3 or len(Fv) < 3:
            return out
        Ls = re.search(r"(\d+\.5)$", m)
        L = float(Ls.group(1)) if Ls else None
        if me.group(2) == "TOT" and L is not None:
            t1, t2 = serie(Cv, "h") + serie(Cv, "a"), serie(Fv, "h") + serie(Fv, "a")
            out.append(f"En los partidos {del_(h)} en casa salen {d1(t1.mean())} {lbl} de media; en los {del_(a)} fuera, {d1(t2.mean())}.")
            k1 = int((t1 > L).sum()) if o == "más" else int((t1 < L).sum())
            k2 = int((t2 > L).sum()) if o == "más" else int((t2 < L).sum())
            out.append(f"{'Más' if o == 'más' else 'Menos'} de {ln(L)}: {_nl(k1)} de {_nl(len(Cv))} veces en casa {del_(h)} y "
                       f"{_nl(k2)} de {_nl(len(Fv))} fuera {del_(a)}.")
        elif me.group(2) in ("L", "V") and L is not None:
            casa = me.group(2) == "L"
            t, X, Y = (h, Cv, Fv) if casa else (a, Fv, Cv)
            pro = serie(X, "h" if casa else "a")
            contra = serie(Y, "h" if casa else "a")     # lo que concede el rival en su condición
            k = int((pro > L).sum()) if o == "más" else int((pro < L).sum())
            verbo = "ve" if me.group(1) == "T" else "saca" if me.group(1) == "C" else "hace"
            out.append(f"{El(t)} {verbo} {d1(pro.mean())} {lbl} por partido {'en casa' if casa else 'fuera'}; "
                       f"{'más' if o == 'más' else 'menos'} de {ln(L)} en {_nl(k)} de {_nl(len(X))}.")
            if me.group(1) != "T":
                out.append(f"{El(a if casa else h)} concede {d1(contra.mean())} {'fuera' if casa else 'en casa'}.")
        elif me.group(2) == "1X2":
            t = {"1": h, "2": a}.get(o)
            if t:
                X, casa = (Cv, True) if t == h else (Fv, False)
                pro, con = (serie(X, "h"), serie(X, "a")) if casa else (serie(X, "a"), serie(X, "h"))
                k = int((pro > con).sum())
                out.append(f"{El(t)} ha tenido más {lbl} que su rival en {_nl(k)} de sus {_nl(len(X))} partidos {'en casa' if casa else 'fuera'}.")
        return out
    if m.startswith("POS_L"):
        Cv, Fv = C.dropna(subset=["hposs"]), F.dropna(subset=["hposs"])
        if len(Cv) >= 3 and len(Fv) >= 3:
            out.append(f"{El(h)} tiene el balón un {round(Cv.hposs.mean())} % del tiempo en casa; {el(a)}, fuera, un {round(100 - Fv.hposs.mean())} %.")
        return out
    if m.startswith("F_TOT"):
        Cv, Fv = C.dropna(subset=["hf", "af"]), F.dropna(subset=["hf", "af"])
        if len(Cv) >= 3 and len(Fv) >= 3:
            out.append(f"En los partidos {del_(h)} en casa se pitan {d1((Cv.hf + Cv.af).mean())} faltas de media; "
                       f"en los {del_(a)} fuera, {d1((Fv.hf + Fv.af).mean())}.")
        return out
    return out


_PQ_AVISO = [False]


def _porque_rec(r: dict, home: str, away: str, res: dict | None = None, as_html: bool = False) -> str:
    """El porqué de una apuesta (19/12/2026): con HTML, el nuevo de `porque.py`; si no cubre el mercado o falla, el de siempre.
    El texto plano (se guarda y apunta las causas de los fallos) sigue siendo el viejo."""
    if as_html:
        try:
            h = _pq.porque_html(r, home, away, res)
            if h:
                return h
        except Exception as ex:
            if not _PQ_AVISO[0]:
                _PQ_AVISO[0] = True
                import sys
                print(f"[aviso] porque.porque_html: {type(ex).__name__}: {ex}", file=sys.stderr)
    return _porque_rec_viejo(r, home, away, res, as_html=as_html)


def _porque_rec_viejo(r: dict, home: str, away: str, res: dict | None = None, as_html: bool = False) -> str:
    """El porqué de una recomendación, para el «Más info» de la ficha del partido y del billete de Apuestas (pedido el
    12/12/2026: «que diga el por qué de cada apuesta, pero que le tengas que apretar a algo tipo "más info"… que no salga
    en la página principal»). Frases cortas con las cifras del modelo, sin fórmulas."""
    res = res or RES_REF.get("res") or {}
    cat = res.get("catalog")
    if cat is None or not r.get("legs"):
        return ""
    mid = r["legs"][0]["match_id"]
    cm = cat[cat.match_id == mid]
    if cm.empty:
        return ""
    P = {(x, y): float(v) for x, y, v in zip(cm.market, cm.outcome, cm.prob)}
    R = {(x, y): float(v) for x, y, v in zip(cm.market, cm.outcome, cm["prob_raw" if "prob_raw" in cm.columns else "prob"])}
    E: dict = {}
    rws = res.get("rows")
    if rws is not None and not rws.empty:
        g = rws[(rws.match_id == mid) & (rws.market == "EXP")]
        for mdl in ("ml", "blend"):      # el blend manda si lo hay
            E.update(dict(zip(g[g.model == mdl].outcome, g[g.model == mdl].value)))
    frases, datos = [], []
    for l in r["legs"]:
        try:
            f = _porque_leg(l["market"], l["outcome"], home, away, P, R, E)
            f = re.sub(r"(?<![\d,])1 goles\b", "un gol", f)
        except Exception:
            f = ""
        for s in re.split(r"(?<=\.) ", f):
            if s and s not in frases:
                frases.append(s)
        try:        # lo que ha pasado esta temporada (18/12/2026)
            for d_ in _datos_leg(l["market"], l["outcome"], home, away, mid):
                if d_ and d_ not in datos:
                    datos.append(d_)
        except Exception as ex:
            print(f"[aviso] datos de la apuesta ({home}-{away}, {l['market']}): {ex}")
    p = round(100 * float(r["prob"]))
    l0 = r["legs"][0]
    if len(r["legs"]) == 1 and l0["market"] == "DOBLE" and l0["outcome"] in ("1X", "X2"):   # que cuadre con las dos cifras de arriba
        k = "1" if l0["outcome"] == "1X" else "2"
        if ("1X2", k) in P and ("1X2", "X") in P:
            p = round(100 * P[("1X2", k)]) + round(100 * P[("1X2", "X")])
    # «casi seis de cada diez veces» y no «58 veces de cada 100» (18/12/2026, «frases que suenan a máquina»)
    dz = ("ninguna", "una", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez")
    k = max(1, min(10, round(p / 10)))
    cada = ("casi " if p - 10 * k <= -2 else "algo más de " if p - 10 * k >= 2 else "") + f"{dz[k]} de cada diez veces"
    cierre = ""
    if len(r["legs"]) > 1:
        cierre = f"Las {('dos', 'tres', 'cuatro')[min(len(r['legs']), 4) - 2]} juntas salen {cada}."
    elif r["legs"][0]["market"] not in ("DNB", "1X2"):
        cierre = f"Con todo, sale {cada}."
    if not as_html:
        return " ".join(frases + ([cierre] if cierre else []))
    datos = datos[:5]
    return ((f"<p class='rc-mt'><b>Nuestro cálculo</b>{e(' '.join(frases))}</p>" if frases else "")
            + (f"<p class='rc-mt'><b>Esta temporada</b></p><ul class='rc-dl'>{''.join(f'<li>{e(d_)}</li>' for d_ in datos)}</ul>" if datos else "")
            + (f"<p class='rc-cl'>{e(cierre)}</p>" if cierre else ""))


def _c(v: float) -> str:
    return f"{v:.2f}".replace(".", ",")


def pick_of_day(prev: list) -> str:
    """Primera: la apuesta de la jornada (ver best_bet). Segunda: el signo más claro para la quiniela."""
    from . import crests
    up = [x for x in prev if x[2] == x[2]]
    if not up:
        return ""
    # Segunda lleva «La apuesta de la jornada» como Primera (18/12/2026: «primera, segunda y femenino tiene que ser
    # igual»); el fijo del 1 X 2 queda solo para cuando no hay ninguna recomendada
    b = best_bet([x[5] for x in up if len(x) > 5 and x[5]])
    if config.SEGUNDA and not b:
        x = max(up, key=lambda x: max(x[2], x[3], x[4]))
        k = int(np.argmax([x[2], x[3], x[4]]))
        sid_ = slug(x[5]) if len(x) > 5 and x[5] else ""
        signo = {0: f"gana {nombres.el(x[0])}", 1: "empate", 2: f"gana {nombres.el(x[1])}"}[k]
        pk = pct3([x[2], x[3], x[4]])[k]      # el motivo en una frase corta, como en Primera (10/12/2026)
        from .porque import _cada
        porque = (f"El empate sale {_cada(pk / 100)}." if k == 1 else
                  f"{nombres.el(x[0] if k == 0 else x[1], True)} gana {_cada(pk / 100)}.")
        return (f"<a class='potd' href='#{sid_}'><span class='pz-cr'>{crests.img(x[0], 48)}{crests.img(x[1], 48)}</span>"
                f"<span class='pl'>Fijo de la jornada</span><span class='pv'><b>{'1X2'[k]} · {e(signo[0].upper() + signo[1:])}</b>{e(x[0])} – {e(x[1])}"
                f"<small class='pw'>{e(porque)}</small></span>"
                f"<span class='pgo'>Ver el partido →</span></a>")
    return potd_html(b)


def potd_html(b: dict | None, img=None, nombre=None) -> str:
    """El bloque azul de «La apuesta de la jornada», el mismo en Primera, Segunda y Liga F (18/12/2026: «los 3 bloques
    tienen que ser igual»); Liga F pasa sus escudos y sus nombres cortos."""
    from . import crests
    if not b:
        return ""
    img = img or crests.img
    nombre = nombre or (lambda t: t)
    return (f"<a class='potd' href='#{b['sid']}'><span class='pz-cr'>{img(b['home'], 48)}{img(b['away'], 48)}</span>"
            f"<span class='pl'>La apuesta de la jornada</span>"
            f"<span class='pv'><b>{e(b['label'])}</b>{e(nombre(b['home']))} – {e(nombre(b['away']))}"
            + (f"<small class='pw'>{e(b['porque'])}</small>" if b.get("porque") else "") + "</span>"
            f"<span class='pgo'>Ver el partido →</span></a>")


def balance_tarjetas(md: int, J: dict) -> str:
    """Las tarjetas de cada partido jugado de la jornada (lo que era «El balance»): una etiqueta (sorpresa, tropiezo, goleada,
    partidazo, victoria o empate), el marcador con los escudos y una frase corta, de lo más llamativo a lo más tranquilo."""
    # sin recuentos nuestros en las páginas públicas (6/12/2026); y la jornada se cuenta como el fútbol, sin compararla con
    # lo que pensábamos: nada de «le dábamos un 12 %» ni «era favorito y no ganó» (13/12/2026, «parece que fallemos»)
    from . import crests
    _el, _ca = nombres.el, nombres.con_art
    may = lambda s_: s_[:1].upper() + s_[1:]
    _sids = [str((x.get("info") or {}).get("sid", "")) for x in J.get("done", [])]
    _tm = next((re.match(r"p-(\d{4}-\d{2})", s_) for s_ in _sids if re.match(r"p-(\d{4}-\d{2})", s_)), None)
    tabla = _tabla_antes(md, _tm.group(1) if _tm else None)   # la tabla de la temporada de esa jornada
    pos = lambda tm: tabla.get(tm)
    num = lambda tm: f", {pos(tm)}.º," if pos(tm) else ""
    historias = []      # (peso, frase, etiqueta, nivel, chip)
    for x in J.get("done", []):
        i = x.get("info") or {}
        p, sc = i.get("p"), i.get("score")
        if sc is None:
            continue
        h, a_ = i["home"], i["away"]
        g1, g2 = int(sc[0]), int(sc[1])
        ok_p = bool(p) and all(v == v for v in p)
        real = 0 if g1 > g2 else (1 if g1 == g2 else 2)
        pr = float(p[real]) if ok_p else .5
        k = int(np.argmax(p)) if ok_p else -1
        fav = [h, None, a_][k] if k in (0, 2) else None
        gan = h if g1 > g2 else (a_ if g2 > g1 else None)
        per = (a_ if gan == h else h) if gan else None
        marc = f"{g1}-{g2}"
        if gan and fav and gan != fav and pr < .3 and not (pos(gan) and pos(per) and pos(gan) < pos(per)):   # el de abajo gana al de arriba
            donde = f"gana en el campo {_ca(per, 'de')}" if gan == a_ else f"gana {_ca(per, 'a')}"
            fr = f"{may(_el(gan))}{num(gan)} {donde}{num(per).rstrip(',')}"
            historias.append((3 + (1 - pr), fr, "Sorpresa", "lo", f"{nombres.corto(gan)} da la campanada"))
        elif gan is None and fav and float(p[k]) >= .5 and g1 + g2 < 5:   # solo un favorito claro «tropieza»; 3-3 es partidazo
            fr = (f"{may(_el(fav))} se deja dos puntos en casa ante {_el(a_)}" if fav == h
                  else f"{may(_el(fav))} no pasa del empate en el campo {_ca(h, 'de')}")
            historias.append((2 + (1 - pr), fr, "Tropiezo", "md", f"{nombres.corto(fav)} se deja puntos"))
        elif gan and abs(g1 - g2) >= 3:
            fr = (f"{may(_el(gan))} golea {marc} en el campo {_ca(per, 'de')}" if gan == a_
                  else f"{may(_el(gan))} golea {marc} {_ca(per, 'a')}")
            historias.append((2.5, fr, "Goleada", "hi", f"{nombres.corto(gan)} golea"))
        elif g1 + g2 >= 5:
            fr = (f"{nombres.corto(h)} y {nombres.corto(a_)} empatan a {('dos', 'tres', 'cuatro', 'cinco')[min(g1, 5) - 2] if g1 >= 2 else g1}"
                  if gan is None else f"{g1 + g2} goles entre {nombres.corto(h)} y {nombres.corto(a_)}")
            historias.append((2.2, fr, "Partidazo", "md", f"{g1 + g2} goles"))
        elif gan:
            historias.append((1, "", "Victoria", "hi", f"{nombres.corto(gan)}, {'en casa' if gan == h else 'fuera'}"))
        else:
            historias.append((0.8, "", "Empate", "md", "Reparto de puntos"))
        historias[-1] = historias[-1] + ((f"<a class='np-c lv-{historias[-1][3]}' href='#{i['sid']}'><i class='np-tag'>{e(historias[-1][2])}</i>"
                                          f"<span class='np-t'>{crests.img(h, 20)}<b>{marc}</b>{crests.img(a_, 20)}</span>"
                                          f"<small>{e(historias[-1][4])}</small></a>"),)
    return "".join(x[5] for x in sorted(historias, key=lambda t_: -t_[0]))


def _tabla_antes(md, season: str | None = None) -> dict:
    """Puesto de cada equipo en la clasificación antes de esa jornada (puntos, diferencia de goles y goles a favor)."""
    try:
        m = MATCHES_REF.get("m")
        cur = season if season in set(m.season) else m[m.played].season.max()
        pl = m[m.played & (m.season == cur) & (pd.to_numeric(m.matchday, errors="coerce") < float(md))]
        st = {}
        for r in pl.itertuples():
            for tm, gf, gc in ((r.home, r.fthg, r.ftag), (r.away, r.ftag, r.fthg)):
                s_ = st.setdefault(tm, [0, 0, 0])
                s_[0] += 3 if gf > gc else (1 if gf == gc else 0); s_[1] += int(gf) - int(gc); s_[2] += int(gf)
        orden = sorted(st, key=lambda tm: (-st[tm][0], -st[tm][1], -st[tm][2], tm))
        return {tm: n + 1 for n, tm in enumerate(orden)} if len(pl) else {}
    except Exception:
        return {}


_PIDS: dict = {}


def jl(name, team: str | None = None) -> str:
    """El nombre de un jugador como enlace a su ficha (#j/<id>) si la tiene esta temporada; si no, solo el nombre."""
    if not _PIDS:
        try:
            m = MATCHES_REF.get("m")
            ps = db.load_table("player_stats")
            if m is not None:
                ps = ps[ps.match_id.isin(set(m[m.season == m[m.played].season.max()].match_id))]
            ps = ps.dropna(subset=["player_id"])
            _PIDS.update({(t, n): _pid(i) for t, n, i in zip(ps.team, ps.player, ps.player_id)})
            uno = ps.groupby("player").player_id.nunique()
            _PIDS.update({("", n): _pid(ps[ps.player == n].player_id.iloc[0]) for n in uno[uno == 1].index})
        except Exception:
            _PIDS["_"] = ""
    n = str(name or "")
    pid = _PIDS.get((team, n)) if team else None
    pid = pid or _PIDS.get(("", n))
    if not pid and team and n:
        pid = _pid_parecido(team, n)
    return f"<a class='pl' href='#j/{pid}'>{e(n)}</a>" if pid else e(n)


_PARECIDOS: dict = {}


def _pid_parecido(team: str, n: str) -> str:
    """El id del ÚNICO jugador de la plantilla que es esa persona con el nombre más largo o más corto («Pablo Gavián» /
    «Pablo Gavián Alonso»); "" si no hay ninguno o hay dos."""
    k = (team, n)
    if k not in _PARECIDOS:
        from .convocatoria import mismo
        ids = {p for k2, p in _PIDS.items() if isinstance(k2, tuple) and k2[0] == team and mismo(n, k2[1])}
        _PARECIDOS[k] = ids.pop() if len(ids) == 1 else ""
    return _PARECIDOS[k]


def _pid(x) -> str:
    try:
        return str(int(float(x)))
    except (TypeError, ValueError):
        return str(x)


_ENL_CACHE: dict = {}


def _enlaza_nombres(t: str, equipos) -> str:
    """Texto escapado con la primera mención de cada jugador de esos equipos enlazada a su ficha: por el nombre completo
    o, si no se confunde con otro de esos equipos, solo por el apellido («Karrikaburu»). Sin distinguir tildes, porque
    las actas a veces las pierden."""
    import unicodedata
    t = str(t or "")
    jl("")      # carga los ids de la temporada
    eqs = set(equipos)
    if not t or not eqs:
        return e(t)
    base = lambda s_: "".join(unicodedata.normalize("NFD", c)[0] for c in s_)
    full = {}
    for (tm, n), pid in _PIDS.items():
        if tm in eqs and n and pid:
            full.setdefault(base(n), f"#j/{pid}")
    try:        # los entrenadores también se pulsan y abren su ficha (13/12/2026)
        from .equipos import tslug as _ts
        from . import entrenadores as _entr
        _E = _entr.cargar()
        for tm in eqs:
            en_ = (_E.get(tm) or {}).get("entrenador")
            if en_:
                full.setdefault(base(_nombre_ent(en_)), f"#ent-{_ts(tm)}")
    except Exception:
        pass
    clubes = {base(x) for t_ in eqs for x in (t_, nombres.corto(t_), nombres.oficial(t_))}
    aps: dict = {}
    for n, pid in full.items():
        ps = n.split()
        if len(ps) >= 2 and len(ps[-1]) >= 4 and ps[-1][0].isupper():
            aps.setdefault(ps[-1], set()).add(pid)
    cand = dict(full)
    for ap, pids in aps.items():
        if len(pids) == 1 and ap not in cand and not any(ap in c for c in clubes):
            cand[ap] = next(iter(pids))
    # 14/12/2026: a muchos se les nombra por el nombre de pila («Vinicius», de «Vinícius Júnior»; «Fermín»): cualquier
    # palabra del nombre vale si solo la tiene uno de los jugadores y entrenadores de esos equipos
    cuenta: dict = {}
    for n, pid in full.items():
        for w in set(n.split()):
            cuenta.setdefault(w, set()).add(pid)
    for w, pids in cuenta.items():
        if (len(pids) == 1 and len(w) >= 4 and w[0].isupper() and w not in cand and w not in ("Junior", "Filho", "Neto")
                and not any(w in c for c in clubes)):
            cand[w] = next(iter(pids))
    # 20/12/2026: un apellido con partícula («De Jong», «Le Normand», «van Dijk») se enlaza entero cuando la partícula va delante
    PART = {"de", "del", "la", "las", "los", "van", "von", "der", "den", "da", "das", "do", "dos", "di", "le", "el", "al"}
    for n, pid in full.items():
        ps = n.split()
        k = len(ps) - 1
        while k >= 1 and ps[k - 1].lower() in PART:
            k -= 1
        if len(ps) >= 2 and 1 <= k < len(ps) - 1:
            ap_ = " ".join(ps[k:])
            for v_ in {ap_, ap_[0].upper() + ap_[1:], ap_[0].lower() + ap_[1:]}:
                cand.setdefault(v_, pid)
    plano = base(t)
    if len(plano) != len(t):
        return e(t)
    # 21/12/2026: jugadores de otros equipos de la liga, solo por el nombre completo y si no hay dos iguales («Hugo López», del
    # Andorra, en una frase sobre el Eldense); y los árbitros con ficha («Gorka Etayo» → «Gorka Etayo Herrera»). Se calcula una vez
    # por pareja de equipos (esta función se llama por cada párrafo)
    try:
        from . import arbitro as _arb_
        _nref = len(_arb_.NOMBRES)
    except Exception:
        _arb_, _nref = None, 0
    kc = (frozenset(eqs), len(_PIDS), _nref)
    if kc not in _ENL_CACHE:
        ajenos_, por_nombre_ = {}, {}
        for (tm, n), pid in _PIDS.items():
            if n and pid:
                por_nombre_.setdefault(base(n), set()).add(f"#j/{pid}")
                if tm not in eqs and len(n.split()) >= 2:
                    ajenos_.setdefault(base(n), set()).add(f"#j/{pid}")
        refs_ = {}
        if _arb_ is not None:
            for n_ in _arb_.NOMBRES:
                ps_ = base(n_).split()
                for k_ in {" ".join(ps_), " ".join(ps_[:2]) if len(ps_) >= 3 else ""}:
                    if k_ and len(k_.split()) >= 2:
                        refs_.setdefault(k_, set()).add("#" + _arb_.aid(n_))
        de_pila_ = {n.split()[0] for n in por_nombre_ if len(n.split()[0]) >= 3 and n.split()[0].lower() not in PART}
        _ENL_CACHE.clear() if len(_ENL_CACHE) > 400 else None
        rev_ = {}
        for n, pids in ajenos_.items():
            if len(pids) == 1:
                rev_.setdefault(next(iter(pids)), set()).update(n.split())
        _ENL_CACHE[kc] = (ajenos_, por_nombre_, refs_, de_pila_, rev_)
    ajenos, por_nombre, refs, de_pila, rev = _ENL_CACHE[kc]
    ext = set()
    for n, pids in ajenos.items():
        if n in plano and len(pids) == 1 and n not in cand and len(por_nombre.get(n, ())) == 1:
            cand[n] = next(iter(pids)); ext.add(n)
    for k_, pids in refs.items():
        if k_ in plano and len(pids) == 1 and k_ not in cand:
            cand[k_] = next(iter(pids))
    _cv = set(cand.values())
    nombres_de = {k_: set(v_) for k_, v_ in rev.items() if k_ in _cv}
    for n, pid in full.items():
        nombres_de.setdefault(pid, set()).update(n.split())
    todos = []      # todas las menciones, sin pisarse (los nombres largos primero); luego, la primera de cada jugador
    for k in sorted(cand, key=len, reverse=True):
        for m_ in re.finditer(rf"(?<![\w]){re.escape(k)}(?![\w])", plano):
            if any(a < m_.end() and m_.start() < b for a, b, _ in todos):
                continue
            if k not in full and k not in ext and not cand[k].startswith("#ar-"):
                # un nombre de pila delante que no es el suyo («Hugo López» no es Roberto López): no se enlaza
                pv = re.search(r"([A-ZÁÉÍÓÚÑ][\w]+)\s+$", plano[:m_.start()])
                if pv and pv.group(1) in de_pila and not any(x.startswith(pv.group(1)) or pv.group(1).startswith(x)
                                                           for x in nombres_de.get(cand[k], ())):
                    continue
            todos.append((m_.start(), m_.end(), cand[k]))
    if any(x[2] in {cand[n] for n in ext} for x in todos):      # una frase sobre otro equipo: sus apellidos sueltos, si no hay duda
        ap2 = {}
        for n, pids in ajenos.items():
            ps = n.split()
            if len(ps[-1]) >= 5 and ps[-1][0].isupper():
                ap2.setdefault(ps[-1], set()).update(pids)
        usados_ap = {w for w in cand}
        for ap, pids in ap2.items():
            if ap in plano and len(pids) == 1 and ap not in usados_ap and not any(ap in c for c in clubes) \
                    and not any(w.split()[-1] == ap for w in full):
                for m_ in re.finditer(rf"(?<![\w]){re.escape(ap)}(?![\w])", plano):
                    if not any(a < m_.end() and m_.start() < b for a, b, _ in todos):
                        todos.append((m_.start(), m_.end(), next(iter(pids))))
    usados, tramos = set(), []
    for a, b, pid in sorted(todos):
        if pid not in usados:
            usados.add(pid); tramos.append((a, b, pid))
    out, i = "", 0
    for a, b, pid in tramos:
        out += e(t[i:a]) + (f"<a class='en-a' href='{pid}'>{e(t[a:b])}</a>" if pid.startswith(("#ent-", "#ar-"))
                            else f"<a class='pl' href='{pid}'>{e(t[a:b])}</a>")
        i = b
    return out + e(t[i:])


_BIO_ACENTOS: dict = {}


def _acentos(nombre, pid=None) -> str:
    """El nombre con sus tildes cuando la fuente de las actas las pierde («Alvaro Marin» → «Álvaro Marín»): se toman de la
    página de Wikipedia de su biografía (data/jugadores_bio.json), palabra a palabra y solo si coinciden sin tildes."""
    import unicodedata
    from urllib.parse import unquote
    n = str(nombre or "")
    if not n or pid is None:
        return n
    if not _BIO_ACENTOS:
        try:
            _BIO_ACENTOS.update(json.loads((config.ROOT / "data" / "jugadores_bio.json").read_text(encoding="utf-8")))
        except Exception:
            _BIO_ACENTOS["_"] = {}
    wiki = ((_BIO_ACENTOS.get(_pid(pid)) or {}).get("wd") or {}).get("wiki") or ""
    if not wiki:
        return n
    titulo = re.sub(r"\s*\(.*?\)", "", unquote(wiki.rsplit("/", 1)[-1]).replace("_", " "))
    llano = lambda w: "".join(c for c in unicodedata.normalize("NFD", w) if unicodedata.category(c) != "Mn").lower()
    con = {llano(w): w for w in titulo.split() if w and not w.isascii()}

    def una(w):
        x = con.get(llano(w))
        if not x or not w.isascii() or len(x) != len(w):
            return w
        return "".join(a if a.isascii() and a.lower() == b.lower() else (b.upper() if a.isupper() else b.lower()) for a, b in zip(w, x))
    return " ".join(una(w) for w in n.split())


_MAPA_ACENTOS: dict = {}


def mapa_acentos() -> dict:
    """«Alvaro Marin» → «Álvaro Marín» para los jugadores de la base de esta liga cuyo nombre en las actas pierde las
    tildes (las de su biografía, `_acentos`). Solo nombres de dos palabras o más y sin dudas: si el mismo nombre sin tildes
    es de dos jugadores que lo escriben distinto, no se toca."""
    if _MAPA_ACENTOS.get(config.LIGA) is None:
        m, dudas = {}, set()
        try:
            ps = db.query("SELECT DISTINCT player_id, player FROM player_stats WHERE minutes > 0")
        except Exception:
            ps = pd.DataFrame(columns=["player_id", "player"])
        quien: dict = {}
        for pid, n in zip(ps.player_id, ps.player):
            n = str(n or "")
            quien.setdefault(n, set()).add(_pid(pid))
            a = _acentos(n, pid)
            if a != n and len(n.split()) >= 2:
                if m.get(n, a) != a:
                    dudas.add(n)
                m[n] = a
        dudas |= {n for n in m if len(quien.get(n, ())) > 1}   # dos jugadores con ese nombre: no se sabe de cuál se habla
        _MAPA_ACENTOS[config.LIGA] = {k: v for k, v in m.items() if k not in dudas}
    return _MAPA_ACENTOS[config.LIGA]


def con_acentos(texto: str, mapa: dict | None = None) -> str:
    """Pone las tildes a los nombres de `mapa_acentos` en todo el texto (página o JSON), como palabras enteras: así el
    mismo jugador sale igual en Estadísticas, en la carrera del pichichi, en la plantilla y en su ficha (11/12/2026)."""
    mapa = mapa_acentos() if mapa is None else mapa
    if not mapa or not texto:
        return texto
    rx = re.compile(r"(?<![\w-])(" + "|".join(re.escape(k) for k in sorted(mapa, key=len, reverse=True)) + r")(?![\w-])")
    return rx.sub(lambda m_: mapa[m_.group(1)], texto)


def jornada_actual() -> int:
    """La jornada que se juega a continuación: la más baja que aún tenga por jugar al menos la mitad de sus partidos o
    alguno en los próximos 3 días. Así unos aplazados sueltos de una jornada ya jugada (p. ej. tres partidos movidos a
    un miércoles) no tapan la jornada del fin de semana, y el último partido del lunes sí sale en la suya."""
    mds = sorted(JD)
    if not mds:
        return 0
    pending = [m for m in mds if JD[m]["up"]]
    if not pending:   # nada en curso: la siguiente jornada del calendario o, si no hay, la última jugada
        fut = [m for m in mds if JD[m].get("fut")]
        return min(fut) if fut else max(mds)
    now = pd.Timestamp.now(tz="Europe/Madrid")

    def _tz(k):
        k = pd.Timestamp(k)
        return k.tz_localize("Europe/Madrid") if k.tzinfo is None else k
    def _aplazada(m):   # le quedan pocos partidos y el resto se jugó hace más de una semana: son aplazados sueltos
        J = JD[m]
        if len(J["up"]) >= len(J["done"]) or not J["done"]:
            return False
        return max(_tz(x["ko"]) for x in J["done"]) < now - pd.Timedelta(days=7)
    cand = [m for m in pending if not _aplazada(m) and (len(JD[m]["up"]) >= len(JD[m]["done"])
            or min(_tz(x["ko"]) for x in JD[m]["up"]) <= now + pd.Timedelta(days=3))]
    return min(cand or [m for m in pending if not _aplazada(m)] or pending)


def portada_json(md: int) -> None:
    """Resumen de la jornada para la portada común (El Laboratorio): se guarda junto a los datos de la liga."""
    import json as _json
    try:
        m = MATCHES_REF.get("m")
        J = JD.get(md) or {}
        # para las tarjetas de crónica de la portada: quién marcó y las cifras del partido
        mi = m.set_index("match_id")
        try:
            ps_g = db.load_table("player_stats")
            ps_g = ps_g[(ps_g.totalGoals > 0) & ps_g.match_id.isin(set(m[m.played & (m.season == m[m.played].season.max())].match_id))]
        except Exception:
            ps_g = None
        try:     # goles en propia puerta (narración): «En propia puerta» en el lado del que se beneficia
            og_ = db.query("SELECT match_id, side, COUNT(*) n FROM pbp_goals WHERE propia = 1 GROUP BY match_id, side")
            og_ = {(x.match_id, x.side): int(x.n) for x in og_.itertuples()}
        except Exception:
            og_ = {}
        def jugado(mid):
            out_ = {}
            try:
                r = mi.loc[mid]
                par = lambda a_, b_: [int(r[a_]), int(r[b_])] if r[a_] == r[a_] and r[b_] == r[b_] else None
                st_ = {"tiros": par("hs", "as_"), "puerta": par("hst", "ast"), "corners": par("hc", "ac"),
                       "pos": int(round(float(r["hposs"]))) if r["hposs"] == r["hposs"] else None}
                out_["st"] = {k: v for k, v in st_.items() if v is not None}
                if ps_g is not None:
                    g = ps_g[ps_g.match_id == mid].sort_values("totalGoals", ascending=False)
                    out_["gol"] = [[[x.player, int(x.totalGoals)] for x in g[g.team == t].itertuples()]
                                   + ([["En propia puerta", og_[(mid, sd)]]] if og_.get((mid, sd)) else []) for t, sd in ((r["home"], "home"), (r["away"], "away"))]
            except Exception:
                pass
            return out_
        def clean(x):
            p = x.get("p")
            d = {"home": x["home"], "away": x["away"], "mid": x["mid"], "sid": x["sid"], "ko": str(x["ko"]),
                 "score": list(x["score"]) if x.get("score") is not None else None,
                 "p": [float(v) for v in p] if p is not None and all(v == v for v in p) else None}
            if d["score"] is not None:
                d.update(jugado(x["mid"]))
            return d
        rows = [clean(x["info"]) for x in J.get("up", []) + J.get("done", []) if x.get("info")]
        lim = pd.Timestamp.now(tz="Europe/Madrid") + pd.Timedelta(days=10)
        for m_, J_ in JD.items():   # partidos de otras jornadas que se juegan estos días (adelantados o aplazados)
            if m_ == md:
                continue
            for x in J_.get("up", []):
                k = pd.Timestamp(x["ko"])
                k = k.tz_localize("Europe/Madrid") if k.tzinfo is None else k
                if x.get("info") and k <= lim:
                    rows.append({**clean(x["info"]), "otra": int(m_)})
        prev_done = [clean(x["info"]) for x in (JD.get(md - 1) or {}).get("done", []) if x.get("info")]
        fm = featured_match(md, J) if J else None
        pick = None
        up = [x for x in J.get("prev", []) if x[2] == x[2]]
        if up and J.get("up"):
            pick = best_bet([x[5] for x in up if len(x) > 5 and x[5]])   # Segunda, igual que Primera (18/12/2026)
            if config.SEGUNDA and not pick:
                x = max(up, key=lambda x: max(x[2], x[3], x[4]))
                k = int(np.argmax([x[2], x[3], x[4]]))
                pick = {"label": f"Fijo: {'1X2'[k]}", "home": x[0], "away": x[1], "prob": float(max(x[2], x[3], x[4])), "value": None}
        season = m[m.played].season.max()
        pl = m[m.played & (m.season == season)]
        st = {}
        for r in pl.itertuples():
            for t, gf, ga in ((r.home, r.fthg, r.ftag), (r.away, r.ftag, r.fthg)):
                d = st.setdefault(t, {"team": t, "pj": 0, "pts": 0, "dg": 0, "gf": 0, "form": ""})
                d["pj"] += 1; d["dg"] += int(gf - ga); d["gf"] += int(gf); d["pts"] += 3 if gf > ga else (1 if gf == ga else 0)
                d["form"] = (d["form"] + ("G" if gf > ga else ("E" if gf == ga else "P")))[-5:]
        table = sorted(st.values(), key=lambda d: (-d["pts"], -d["dg"], -d["gf"], d.get("team", "")))
        mv_ = movimiento_tabla(pl)
        for d in table:
            if d["team"] in mv_:
                d["mv"] = mv_[d["team"]]
        scorers, assisters = [], []
        try:
            ps = db.load_table("player_stats")
            ps = nombres.un_nombre(ps[ps.match_id.isin(set(pl.match_id))])
            ps = ps.sort_values("match_id")
            agg = ps.groupby("player_id").agg(player=("player", "last"), team=("team", "last"), goals=("totalGoals", "sum"),
                                              assists=("goalAssists", "sum"), shots=("totalShots", "sum"), mins=("minutes", "sum"),
                                              pj=("minutes", lambda v: int((v > 0).sum())))
            top = agg.sort_values(["goals", "assists", "mins", "player"], ascending=[False, False, True, True]).head(5)
            scorers = [{"player": r.player, "team": r.team, "goals": int(r.goals), "assists": int(r.assists), "pj": int(r.pj),
                        "shots": int(r.shots), "mpg": int(round(r.mins / r.goals)) if r.goals else None, "pid": _pid(pid)}
                       for pid, r in top.iterrows()]
            ta = agg.sort_values(["assists", "goals", "mins", "player"], ascending=[False, False, True, True]).head(3)
            assisters = [{"player": r.player, "team": r.team, "assists": int(r.assists), "pid": _pid(pid)} for pid, r in ta.iterrows()]
        except Exception:
            pass
        try:
            apuestas = recap.rec_balance(m, int(md))
        except Exception:
            apuestas = None
        # cada jornada de la temporada en cifras (partidos, goles y reparto local/empate/visitante), para el resumen de la portada
        jstats = {}
        for j_, g_ in pl.groupby("matchday"):
            jstats[str(int(j_))] = [int(len(g_)), int((g_.fthg + g_.ftag).sum()), int((g_.fthg > g_.ftag).sum()),
                                    int((g_.fthg == g_.ftag).sum()), int((g_.fthg < g_.ftag).sum())]
        # los goles y las rojas de cada partido de las dos últimas jornadas jugadas, para la línea pequeña de «Así fue la
        # jornada» de la Portada (aprobada el 14/12/2026)
        gmin = {}
        try:
            for r_ in pl[pl.matchday.isin(sorted(pl.matchday.dropna().unique())[-2:])].itertuples():
                mk_ = _fx.mini_marcas(r_, incidencias(r_.match_id))
                if mk_:
                    gmin[f"{r_.home}|{r_.away}"] = mk_
        except Exception as ex_:
            print(f"[portada] sin la línea de goles: {ex_}")
        out = {"md": int(md), "featured": clean(fm) if fm else None, "rows": rows, "prev": prev_done, "pick": pick, "apuestas": apuestas,
               "jstats": jstats, "gmin": gmin,
               # los últimos partidos jugados (la portada los saca de la base por fecha, sean de la jornada que sean)
               "jugados": {mid_: jugado(mid_) for mid_ in pl.sort_values("date").tail(16).match_id},
               "table": table, "scorers": scorers, "assisters": assisters, "updated": pd.Timestamp.now(tz="Europe/Madrid").isoformat()}
        # «El dato» (47A) y el muro de cifras de la temporada (28A), aprobados el 10/12/2026: si fallan, la portada sigue sin ellos
        try:
            out["datos"] = _tx.datos_del_dia(m)
        except Exception as ex_:
            print(f"[portada] sin «El dato»: {ex_}")
        try:
            out["cifras"] = _tx.cifras_temporada(m)
        except Exception as ex_:
            print(f"[portada] sin las cifras de la temporada: {ex_}")
        (config.DATA_DIR / "portada.json").write_text(con_acentos(_json.dumps(out, ensure_ascii=False, indent=1)))   # «Álvaro Marín», como en el panel
    except Exception as ex:
        print(f"[portada] no se pudo guardar el resumen: {ex}")


def jornadas_html(R: pd.DataFrame) -> tuple[str, str]:
    """(navegador de jornadas con su análisis, balance de todas las jornadas)."""
    from . import jornadas
    if not JD:
        return "", ""
    mds = sorted(JD)
    default = jornada_actual()
    opts = "".join(f"<option value='{m}'{' selected' if m == default else ''}>Jornada {m}</option>" for m in mds)
    portada_json(default)
    blocks = []
    for m in mds:
        J = JD[m]
        allr = sorted(J["up"] + J["done"] + J.get("fut", []), key=lambda x: pd.Timestamp(x["ko"]))
        days, cur = "", None
        today = pd.Timestamp.now(tz="Europe/Madrid").normalize()
        for x in allr:
            kd = pd.Timestamp(x["ko"])
            kd = kd.tz_localize("Europe/Madrid") if kd.tzinfo is None else kd.tz_convert("Europe/Madrid")
            dl = _day_label(kd)
            if x.get("pc"):   # sin día ni hora fijados: la fecha del calendario es la de la jornada (14/12/2026)
                dl = f"Jornada del {dl.split(' ', 1)[-1]} · día y hora por confirmar"
            if dl != cur:
                days += ("</div>" if cur else "") + f"<h3 class='day' data-day='{kd:%Y-%m-%d}'>{e(dl)}<em class='rel' hidden></em></h3><div class='fxs'>"
                cur = dl
            days += x["html"]
        days += "</div>" if cur else ""
        if m == default:   # partidos de otras jornadas que se juegan estos días (adelantados o aplazados)
            lim = pd.Timestamp.now(tz="Europe/Madrid") + pd.Timedelta(days=10)
            otros = []
            for m2, J2 in JD.items():
                if m2 == m:
                    continue
                for x in J2["up"]:
                    k2 = pd.Timestamp(x["ko"])
                    k2 = k2.tz_localize("Europe/Madrid") if k2.tzinfo is None else k2.tz_convert("Europe/Madrid")
                    if k2 <= lim:
                        otros.append((k2, m2, x))
            if otros:
                otros.sort(key=lambda t: t[0])
                labs_ = [f"{_day_label(k2)} · jornada {m2}{' · aplazado' if m2 < m else ''}" for k2, m2, _ in otros]   # una cabecera por día y jornada
                days += ("<h3 class='day otras'>También estos días · de otras jornadas</h3><div class='fxs'>"
                         + "".join((f"<div class='fx-o'><span>{e(lab_)}</span></div>" if lab_ != ant_ else "") + x["html"]
                                   for (k2, m2, x), lab_, ant_ in zip(otros, labs_, [None] + labs_[:-1]))
                         + "</div>")
        ok_n = sum(1 for x in J["done"] if "hit yes" in x["html"]); tot_n = sum(1 for x in J["done"] if "class='hit" in x["html"])
        tally = (f"<p class='tally'>Signo acertado en <b>{ok_n} de {tot_n}</b> partidos jugados de esta jornada.</p>" if tot_n else "")
        # 21/12/2026 (tras P4): «La apuesta de la jornada» vuelve justo después del partido de la jornada y antes de la lista de partidos; P6: un solo resumen de la jornada (cifras, historias y, plegadas, las tarjetas de cada partido) donde
        # estaba «El balance». La lista va en su propia caja (`jdays`) para que el móvil pueda ordenar los bloques
        blocks.append(f"""<div class="jd" data-jd="{m}" id="jornada-{m}"{'' if m == default else ' hidden'}>
  {hero_html(featured_match(m, J), RES_REF.get('res', {}))}
  {pick_of_day(J['prev']) if J['up'] else ''}
  <div class="jdays">{days}</div>
  {_je.previsiones_html(J, MATCHES_REF.get("m"))}
  {cinco_lineas_html(m, J, R)}
  {_je.designaciones_html(J, MATCHES_REF.get("m"))}
</div>""")
    # «Ir a la actual» (10/12/2026): sale cuando se está viendo otra jornada y devuelve a la de esta semana
    nav = f"""<div class="jnav-w"><button type="button" class="jnow" data-j="{default}" hidden>↺ Ir a la actual</button><div class="jnav" role="group" aria-label="Elegir jornada">
  <button type="button" data-d="-1" aria-label="Jornada anterior">‹</button>
  <select id="jsel" aria-label="Jornada">{opts}</select>
  <button type="button" data-d="1" aria-label="Jornada siguiente">›</button></div></div><!--JBLOCKS-->{''.join(blocks)}"""
    bal = ""
    if R is not None and not R.empty:
        rows = []
        for m, g in R.groupby("jornada"):
            S = jornadas.summarize(g)
            c = lambda ok, n, ex: f"{ok}/{n} <span class='nd'>({ex:.1f})</span>" if n else "–"
            rows.append(f"<tr><td class='l'>Jornada {m}</td><td>{S['partidos']}</td><td>{c(S['fav_ok'], S['partidos'], S['fav_exp'])}</td>"
                        f"<td>{c(S['tesis_ok'], S['tesis_n'], S['tesis_exp'])}</td><td>{c(S['seguros_ok'], S['seguros_n'], S['seguros_exp'])}</td>"
                        f"<td>{c(S['combos_ok'], S['combos_n'], S['combos_exp'])}</td></tr>")
        T = jornadas.summarize(R)
        c = lambda ok, n, ex: f"<b>{ok}/{n}</b> <span class='nd'>({ex:.1f})</span>" if n else "–"
        rows.append(f"<tr><td class='l'><b>Total</b></td><td><b>{T['partidos']}</b></td><td>{c(T['fav_ok'], T['partidos'], T['fav_exp'])}</td>"
                    f"<td>{c(T['tesis_ok'], T['tesis_n'], T['tesis_exp'])}</td><td>{c(T['seguros_ok'], T['seguros_n'], T['seguros_exp'])}</td>"
                    f"<td>{c(T['combos_ok'], T['combos_n'], T['combos_exp'])}</td></tr>")
        bal = ("<div class='tbl-wrap'><table><thead><tr><th class='l'>Jornada</th><th>Partidos</th><th>Ganó el favorito</th><th>Tesis</th>"
               "<th>La recomendada</th><th>Con más cuota</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>"
               "<p class='note'>Cumplidos / total y, entre paréntesis, lo esperado según las probabilidades que dimos antes de cada partido. "
               "Solo cuentan pronósticos emitidos antes del inicio. Si lo cumplido se mantiene cerca de lo esperado, el modelo está bien "
               "calibrado; para saber si ganamos dinero hace falta además comparar con las cuotas reales.</p>")
    return nav, bal


def match_views(res) -> tuple[str, str]:
    """(lista con mini resumen por partido, fichas completas de cada partido)."""
    from .features import LAST
    target, c, safe = res["target"], res["catalog"], res["safe"]
    if MATCHES_REF.get("m") is not None:
        _af.preparar(MATCHES_REF["m"])   # medias y puestos de «A favor y en contra», una vez
    an = LAST.get("an")
    rows, details, last_day = [], [], None
    from .recap import kickoff_utc
    ko_es = dict(zip(target.match_id, kickoff_utc(target).dt.tz_convert("Europe/Madrid")))   # hora peninsular
    try:
        run_es = pd.Timestamp(res["run_id"].split("-", 1)[1].replace("-", ""), tz="UTC").tz_convert("Europe/Madrid")
        run_es = f"{run_es:%H:%M} del {run_es:%d/%m}"
    except (KeyError, ValueError, AttributeError, IndexError):
        run_es = "–"
    lad = (res.get("ladder") or {}).get("sgp", {})
    try:
        run_iso = pd.Timestamp(res["run_id"].split("-", 1)[1].replace("-", ""), tz="UTC").isoformat()
    except (KeyError, ValueError, AttributeError, IndexError):
        run_iso = ""
    for r in target.sort_values(["date", "time", "home"], na_position="last").itertuples():
        cm = c[c.match_id == r.match_id]
        d = {(a, b): v for a, b, v in zip(cm.market, cm.outcome, cm.prob)}
        g = lambda m, o: float(d.get((m, o), np.nan))
        h, dr, a = g("1X2", "1"), g("1X2", "X"), g("1X2", "2")
        z = cm[cm.market.isin(["L_TOT0.5", "V_TOT0.5"]) & (cm.outcome == "menos")].set_index("market").prob_raw
        lh = float(-np.log(max(z.get("L_TOT0.5", np.nan), 1e-9)))
        la = float(-np.log(max(z.get("V_TOT0.5", np.nan), 1e-9)))
        scores = sorted([(o, v) for (m, o), v in d.items() if m == "MARCADOR" and o != "otro"], key=lambda x: -x[1])[:3]
        k = ko_es.get(r.match_id)
        hour = f"{k:%H:%M}" if isinstance(r.time, str) and r.time and k is not None and k is not pd.NaT else ""
        when = fdate(r.date) + (f" · {hour} (hora peninsular)" if hour else "")
        b3 = [getattr(r, k, np.nan) for k in ("b365_h", "b365_d", "b365_a")]
        if all(v == v and v is not None for v in b3):
            odds = f"Cuotas de las casas (1 X 2): {_c(b3[0])} · {_c(b3[1])} · {_c(b3[2])}"
        else:
            odds = "" if pd.isna(r.bet_h) else f"cuotas (media) {r.bet_h:.2f} · {r.bet_d:.2f} · {r.bet_a:.2f}"
        bj = res["bajas"].get(r.match_id, [])
        bj = bajas_con_registro(bj, r.home, r.away, r.date)
        lu_status = res.get("lineups", {}).get(r.match_id)
        confirmed = r.match_id in LAST.get("lineups", {})
        ko_iso = k.tz_convert("UTC").isoformat() if k is not None and k is not pd.NaT else ""
        pp_state = "Con el once confirmado" if confirmed else "Con el once probable"
        # el aviso de que se recalcula solo deja de tener sentido cuando faltan menos de 50 minutos (lo quita el navegador)
        pp_auto = ("" if confirmed or not ko_iso else
                   f'<span class="pp-auto" data-ko="{ko_iso}">. El oficial entra 50 minutos antes del partido</span>')
        doc = res.get("analyst", {}).get(r.match_id)
        sp = safe[safe.match_id == r.match_id]
        fav = max((("1", h, r.home), ("X", dr, "Empate"), ("2", a, r.away)), key=lambda x: x[1] if x[1] == x[1] else -1)
        sid = slug(r.match_id)
        # ---------- fila de la lista
        day = f"Jornada {int(r.matchday)}" if r.matchday == r.matchday else fdate(r.date)
        if day != last_day:
            rows.append(f"<h3 class='day'>{e(day)}</h3>")
            last_day = day
        chips = []
        if doc:
            chips.append("<span class='chip ok'>Previa lista</span>")
        if confirmed:
            chips.append("<span class='chip ok'>Once confirmado</span>")
        if isinstance(r.referee, str) and r.referee:
            chips.append(f"<span class='chip'>Árbitro: {_arb.arb_a(r.referee)}</span>")
        top = sp.iloc[0] if len(sp) else None
        top_txt = (f"<span class='rk'>Más seguro</span> {e(_sel_text(top.market, top.outcome, r.home, r.away))} "
                   f"<b>{nivel_p(top.prob)}</b>") if top is not None else ""
        if config.SEGUNDA and h == h:
            qs, qp = quiniela_sign(h, dr, a)
            top_txt = f"<span class='rk'>Quiniela</span><span>Signo <b>{qs}</b> · {pct(qp)} de acertar</span>"
        rows.append(f"""<a class="mrow" href="#{sid}">
  <span class="mt">{e(hour or "–")}<small>{e(fdate(r.date))}</small></span>
  <span class="mteams"><b>{e(r.home)}</b><b>{e(r.away)}</b></span>
  <span class="mbar">{bar_html(h, dr, a, mini=True)}
    <small>{lh:.1f} – {la:.1f} goles esp. · {e(fav[2])} {pct(fav[1])}</small></span>
  <span class="mpick">{top_txt}<span class="mchips">{"".join(chips)}</span></span>
  <span class="mgo" aria-hidden="true">›</span>
</a>""")
        if r.matchday == r.matchday:
            jd_ = JD.setdefault(int(r.matchday), {"up": [], "done": [], "prev": []})
            jd_["up"].append({"ko": k if k is not None and k is not pd.NaT else pd.Timestamp(r.date, tz="Europe/Madrid"),
                              "html": fx_row(sid, hour, r.home, r.away, (h, dr, a), r.date, ko=k if hour else None),
                              "info": {"home": r.home, "away": r.away, "p": (h, dr, a), "mid": r.match_id, "sid": sid,
                                       "ko": k if hour else pd.Timestamp(r.date), "score": None}})
            jd_["prev"].append((r.home, r.away, h, dr, a, r.match_id, k if hour else pd.Timestamp(r.date), sp.iloc[0] if len(sp) else None))
        # ---------- ficha completa
        lu = LAST.get("lineups", {}).get(r.match_id)
        if lu:
            xi = {"home": lu["home"], "away": lu["away"]}; src = "Once confirmado"
        elif an is not None:
            from . import fichajes as _fc      # la predicción guardada puede ser anterior a la salida
            ex = {t: set(LAST.get("out_players", {}).get(t) or ()) | _fc.se_fue(t) for t in (r.home, r.away)}
            xi = {sd: [(i, an.pos.get(i)) for i in an.once_probable(t, ex.get(t))] for sd, t in (("home", r.home), ("away", r.away))}
            src = "Once probable"
        else:
            xi, src = {}, ""
        if lu:
            fm_xi = lu.get("formation", {})
        elif an is not None:
            from .analysis import usual_formation
            fm_xi = {sd: usual_formation(an.formations[t]) for sd, t in (("home", r.home), ("away", r.away))}
        else:
            fm_xi = {}
        au = res.get("autopsy")
        au = au[au.match_id == r.match_id] if au is not None and not au.empty else None
        bj_html = (f"<p class='note'>Alineaciones: {e(lu_status)}.</p>" if lu_status else "") + bajas_cols(bj, r.home, r.away, apercibidos(MATCHES_REF.get("m"), r.match_id, r.home, r.away), titulo=False)
        picks_html = "".join(safe_card(x, r.home, r.away, r.match_id) for x in sp.itertuples())
        ph, ph_full = players_html(res.get("players"), r.match_id, r.home, r.away, partes=True) or ("", "")
        rws = res.get("rows")
        ps_ = pron_summary(cm, rws[rws.match_id == r.match_id] if rws is not None else None)
        _E = {}
        if rws is not None and not rws.empty:
            _g = rws[(rws.match_id == r.match_id) & (rws.market == "EXP")]
            for _mdl in ("ml", "blend"):      # el blend manda si lo hay
                _E.update(dict(zip(_g[_g.model == _mdl].outcome, _g[_g.model == _mdl].value)))
        # 20/12/2026: una sola cifra por ficha: los goles son los de la cabecera y los mercados (lh, la) y los tiros y córners
        # los de «El partido en 30 segundos» (la lectura); antes «El cruce» y las historias enseñaban los de la fila EXP.
        if lh is not None and la is not None and lh == lh and la == la:
            _E["home_goals"], _E["away_goals"] = float(lh), float(la)
        try:
            _EG = (lectura_memo(r.match_id) or {}).get("guion", {}).get("esperado", {})
            for _k, _a, _b in (("tiros", "hs", "as"), ("corners", "hc", "ac")):
                _vh, _va = (_EG.get(r.home) or {}).get(_k), (_EG.get(r.away) or {}).get(_k)
                if _vh is not None and _va is not None and _vh == _vh and _va == _va:
                    _E[_a], _E[_b] = float(_vh), float(_va)
            # 21/12/2026: la posesión también es la de la lectura («Lo que esperamos» daba 55/45 y «Cifras previstas» 56/44)
            _pa_ = (lectura_memo(r.match_id) or {}).get("guion", {}).get("posesion_a")
            if _pa_ is not None and _pa_ == _pa_:
                _E["hposs"] = float(_pa_)
        except Exception:
            pass
        _je.registrar(r.match_id, _E)   # «Previsiones de la jornada» usa las mismas cifras esperadas que la cabecera
        _hx = {"p": (h, dr, a), "lh": lh, "la": la, "o25": g("TOT2.5", "más"), "E": _E, "bj": bj, "sid": sid,
               "recs": recomendadas(r.match_id, res), "seg": [_sel_text(x.market, x.outcome, r.home, r.away) for x in sp.head(2).itertuples()]}
        _hb, _hov = _fx.historias_partes(r, hour, _hx)   # el botón va sobre el borde de la cabecera; la capa, fuera
        _head = ficha_header(r, _day_label(pd.Timestamp(r.date)), hora=hour, ko=ko_es.get(r.match_id),
                             p=(h, dr, a) if h == h else None, hist=_hb) + _hov
        _lu = lineup_card(r.home, r.away, xi, (an.name if an is not None else {}), fm_xi, (src.split(" (")[0] if src else "Alineaciones"),
                          slug(r.match_id)[2:])
        _quini = (f'<p class="verdict v2"><b>Quiniela: {quiniela_sign(h, dr, a)[0]}</b> · {pct(quiniela_sign(h, dr, a)[1])} de acertar</p>'
                  if config.SEGUNDA and h == h else "")
        # 20/12/2026, orden nuevo de la ficha, aprobado por el usuario: el Resumen va en filas de dos bloques (ordenador) que se apilan
        # en el móvil; si un bloque no existe, su pareja ocupa todo el ancho
        _fr = lambda l, rr: (f'<div class="fr-grid"><div class="fr-l">{l}</div><div class="fr-r">{rr}</div></div>' if l and rr else (l or rr))
        _m_ = MATCHES_REF.get("m")
        # 21/12/2026 (aprobado): «Lo más seguro del partido» sale de «Claves en números» (sigue en Apuestas) y las dos apuestas van
        # en el Resumen, debajo de «El partido en 30 segundos»
        _r_claves = (f'<div class="panel claves"><h3>Claves en números</h3>{prob_block(r.home, r.away, h, dr, a, lh, la, g, scores, odds, None, bar=False)}{_quini}</div>')
        _rec_r = recomendacion_resumen_html(r.match_id, r.home, r.away, res)
        _r_rec = (f'<div class="panel rc-pn"><h3>Nuestra recomendación</h3>{_rec_r}'
                  "<button type='button' class='go-tab af-go' data-go='apuestas'>Por qué, combinadas y más <i aria-hidden='true'>→</i></button></div>"
                  if _rec_r else "")
        _act_t = ""
        try:     # el texto de «La actualidad» (solo con previa del formato nuevo, la que trae «La lectura en tres frases»)
            _S_ = _previa_secciones((doc or {}).get("previa", ""))
            if _S_["plan"] and (_S_["lectura"] or _hay_frases(r.match_id)):
                _act_t = _S_["plan"]
        except Exception as ex:
            print(f"[aviso] actualidad ({r.home}-{r.away}): {ex}")
        # 20/12/2026 (C12): sin bajas, el bloque se queda con su título y una línea (así el once no ocupa todo el ancho)
        _r_bajas = f'<div class="panel bj2-p"><h3>Bajas</h3>{bj_html or "<p class=note>Sin bajas conocidas.</p>"}</div>'

        _r_h2x = (form_html(_m_, r, solo_h2h=True) + _je.derbi_html(r, _m_)) if _m_ is not None else ""
        _r_ejh = _ej.html_(r, _m_, jl) if _m_ is not None else ""
        _r_duelo = _je.duelo_html(r, _m_, bj) if _m_ is not None else ""
        _resumen = (_fr(plan_html(doc, an, r.home, r.away) + _r_rec, _r_claves) + _fr(_lu, _r_bajas) + estado_html(r.home, r.away, r.date, _act_t)
                    + _fr(_r_h2x, _r_ejh) + _r_duelo + press_html(r.home, r.away, 3, mas=news_html(r))
                    + f'<div class="panel pp-panel"><div class="pp"><span class="pp-state{" ok" if confirmed else ""}"><span>{e(pp_state)}{pp_auto}</span></span></div></div>')
        details.append(named_html(f"""<section class="detail" id="{sid}" style="{cc_style(r.home, r.away)}" hidden>
  <a class="back" href="#inicio">← Todos los partidos</a>
  {_head}
  <nav class="fnav" role="tablist" aria-label="Secciones del partido">
    <button type="button" data-ft="resumen" aria-selected="true">Resumen</button>
    <button type="button" data-ft="analisis" aria-selected="false">Análisis</button>
    <button type="button" data-ft="apuestas" aria-selected="false">Apuestas</button>
    {'' if _sin_mercados() else '<button type="button" data-ft="mercados" aria-selected="false">Todos los mercados</button>'}
    <button type="button" data-ft="clasif" aria-selected="false">Clasificación</button>
  </nav>
  <div class="ftab" data-ft="clasif" hidden>{clasif_tab(r.home, r.away)}</div>
  <div class="ftab" data-ft="resumen">
    {_resumen}
  </div>
  <div class="ftab" data-ft="analisis" hidden>
    {(lambda _col, _ax: f"<div class='lc-wrap'>{_ax}{_col}</div>" if _col else _ax)(_fx_col(r, hour, {**_hx, "ko": k if hour else None, "pg": (g('PG', '1'), g('PG', '2'), g('PG', '0')), "scores": scores, "btts": g('BTTS', 'sí'), "t45": g('T_TOT4.5', 'más'), "fallar": _previa_secciones((doc or {}).get("previa", "")).get("fallar", "")}), analisis_html(r, doc, au, an, xi, src, fm_xi, lh, la, bj, pg=(g('PG', '1'), g('PG', '2'), g('PG', '0')), E_ext=_E, ps=ps_))}
  </div>
  {f"""<div class="ftab" data-ft="apuestas" hidden>
    <div class="panel apm-pn"><h3 class="apm-ft">Nuestra recomendación</h3>{billete_html(r.match_id, r.home, r.away, f"{fdate(k)} · {hour}" if hour else f"{fdate(r.date)} · Hora por confirmar", cls=" apm-f", cabecera=False)}</div></div>
    <p class="note">{REC_NOTA}</p>
  </div>""" if _sin_mercados() else f"""<div class="ftab" data-ft="apuestas" hidden>
    <div class="panel apm-pn"><h3 class="apm-ft">Nuestra recomendación</h3>{billete_html(r.match_id, r.home, r.away, f"{fdate(k)} · {hour}" if hour else f"{fdate(r.date)} · Hora por confirmar", cls=" apm-f", cabecera=False)}</div></div>
    <div class="panel"><h3>Lo más seguro</h3><div class="sc-grid">{picks_html or "<p class=note>Ninguna otra apuesta es lo bastante probable.</p>"}</div></div>
    <div class="panel"><h3>Combinadas del partido, de menos a más riesgo</h3>{sgp_html(res.get("sgp", {}).get(r.match_id, []), (sid + "-gen") if lad.get(r.match_id) else None, r.match_id, r.home, r.away)}{_pleg("Combinada a la carta", gen_html(lad.get(r.match_id), sid + "-gen", mid=r.match_id, home=r.home, away=r.away, pares=list(zip(cm.market, cm.outcome)), sin_titulo=True))}</div>
    {f'<div class="panel"><h3>Jugadores</h3>{ph}{_pleg("Ver todos los jugadores", ph_full)}</div>' if ph_full else ''}
  </div>
  <div class="ftab" data-ft="mercados" hidden>
    {_mkui.bloque_html(cm, _nm_mk)}
    {cifras_previstas_html(r, ps_, _E)}
    {_af.cruce_html(r.home, r.away, _E, ps=ps_)}
    {_qt.html(r, jl)}
  </div>"""}
  <a class="back" href="#inicio">← Todos los partidos</a>
</section>""", r.home, r.away))
    return "\n".join(rows), "\n".join(details)


STAKE_W = {"Muy conservadora": 1.0, "Conservadora": 1.0, "Equilibrada": 0.5, "Ambiciosa": 0.5}


def _mine(p: float, compact: bool = False, mid: str = "", sel: str = "", fam: str = "", w: float = 1.0, o: float = 0.0) -> str:
    return ""   # sin casilla para apuntar cuotas (decisión del usuario)


def _leg_x(key: str) -> str:
    return (f'<button type="button" class="leg-x" data-key="{e(key)}" title="Quitar esta selección" '
            f'aria-label="Quitar {e(key)}">✕</button>')


def _cb_ctl(gid: str | None) -> str:
    if not gid:
        return ""
    return ("<div class='cb-ex'></div><div class='cb-ctl'><button type='button' class='cb-swap'>↻ Cambiar combinada</button>"
            "<button type='button' class='cb-reset' hidden>Volver a la recomendada</button><span class='cb-msg' aria-live='polite'></span></div>")


def _leg_vis(l: dict, home: str = "", away: str = "") -> str:
    """Una selección de combinada con el vocabulario de las casas de apuestas («Ambos marcan: Sí»)."""
    try:
        if home and away and l["market"] in mk.BY_KEY:
            return _sel_text(l["market"], l["outcome"], home, away)
    except Exception:
        pass
    return _sel_label(l["market"], l["outcome"])


def sgp_html(lst: list[dict], gid: str | None = None, mid: str = "", home: str = "", away: str = "") -> str:
    """Las cuatro combinadas del mismo partido (una por escalón de riesgo)."""
    if not lst:
        return "<p class='note'>No hay combinaciones del partido en los tramos de cuota.</p>"
    out = []
    for cb in lst:
        legs = "".join(f"<div class='leg'><span>{e(_leg_vis(l, home, away))}</span>"
                       f"<span class='num'>{nivel_p(l['prob'])}{_leg_x(_sel_label(l['market'], l['outcome'])) if gid else ''}</span></div>"
                       for l in cb["legs"])
        out.append(f"""<div class="combo"{f' data-lad="{gid}" data-lo="{cb["tramo"][0]}" data-hi="{cb["tramo"][1]}" data-name="{e(cb["perfil"])}"' if gid else ''}><div class="cb-body"><div class="combo-head cb-nm"><span class="eyebrow">{e(cb['perfil'])}</span><span class="eyebrow">Cuota entre {_c(cb['tramo'][0])} y {_c(cb['tramo'][1])}</span></div>
  <div class="combo-head"><span class="big">{nivel_p(cb['prob'])}</span></div>
  {legs}{_mine(cb.get('prob_modelo', cb['prob']), False, mid, " + ".join(_sel_label(l['market'], l['outcome']) for l in cb['legs']), "crear_apuesta", STAKE_W.get(cb['perfil'], 0.5), cb['odds'])}</div>{_cb_ctl(gid)}</div>""")
    return "<div class='sgp'>" + "".join(out) + "</div>"


def _mil_p(n) -> str:
    """Entero con punto de miles (3.983), como en el resto del panel."""
    try:
        return f"{int(n):,}".replace(",", ".")
    except (TypeError, ValueError):
        return str(n)


def _sg(v, d: int = 1, suf: str = "") -> str:
    """Cifra con signo y coma decimal, sin «-0» ni «+0»: lo que redondea a cero va sin signo (10/12/2026)."""
    t = f"{float(v):+.{d}f}"
    if float(t) == 0:
        t = f"{0:.{d}f}"
    return t.replace(".", ",") + suf


def _fmt_j(x) -> str:
    return "–" if x is None else _sg(x, 2)


def errores_html() -> str:
    """Revisión semanal de errores (errores.py): la última guardada."""
    from . import errores
    o = errores.latest()
    if not o:
        return ""
    con = "".join(f"<li>{e(c)}</li>" for c in o["conclusiones"])
    sor = "".join(f"<li>{e(x['partido'])} {e(x['marcador'])}: le dábamos {pct(x['p'])}</li>" for x in o["resultado"]["sorpresas"])
    big = "".join(f"<li>{e(x['partido'])} · {e(x['stat'])}: esperado {x['esperado']:.1f}, real {x['real']:g}</li>" for x in o["fallos_grandes"])
    rows = "".join(f"<tr><td class='l'>{e(b['nombre'])}</td><td>{_fmt_j(b['jornada'])}</td>"
                   f"<td>{_sg(b['temporada'], 2)}</td>"
                   f"<td>{'patrón' if b['patron'] else ('vigilar' if b.get('vigilar') else 'ruido')}</td></tr>" for b in o["sesgos"])
    return f"""<div class="panel errs"><h3>Revisión de errores · jornada {o['jornada']}</h3>
<ul class="news">{con}</ul>
{f'<p><b>Resultados que veíamos poco probables</b></p><ul class="news">{sor}</ul>' if sor else ''}
{f'<p><b>Fallos grandes en estadísticas (más de 2 desviaciones)</b></p><ul class="news">{big}</ul>' if big else ''}
<details><summary>Sesgo por estadística (real − esperado)</summary><div class="tbl-wrap"><table>
<thead><tr><th class="l">Estadística</th><th>Jorn.</th><th>Temp.</th><th>Lectura</th></tr></thead><tbody>{rows}</tbody></table></div>
<p class="note">Temporada: {o["sesgos"][0]["n"] if o["sesgos"] else 0} partidos. «Patrón» solo si el sesgo de la temporada es claro (t ≥ 2,8 con 30 partidos o más); «vigilar» entre 2 y 2,8. Lo demás es ruido normal de una jornada.</p></details></div>"""


def progress_html() -> str:
    """Sección «¿Estamos mejorando?» (ver progress.py)."""
    from . import progress
    try:
        P = progress.compute()
        T = progress.theses()
    except Exception as ex:
        return f"<p class='note'>Sin métricas de evolución ({e(str(ex))}).</p>"
    if not P:
        return ""
    f3 = lambda x: "–" if x is None else f"{x:.3f}".replace(".", ",")
    ref = P["ref_b"]
    def delta(x):
        if x is None:
            return ""
        d = (ref - x) / ref
        return (f"<span class='up'>▲ {100 * d:.0f} % mejor</span>" if d > 0.01 else
                f"<span class='down'>▼ {100 * -d:.0f} % peor</span>" if d < -0.01 else "<span class='nd'>= igual</span>")
    few = P["n_vivo"] < 80
    def verdict(x):
        if x is None:
            return "–"
        d = (ref - x) / ref
        return f"{100 * d:.0f} % mejor" if d > 0.01 else (f"{100 * -d:.0f} % peor" if d < -0.01 else "Igual")
    tiles = f"""<div class="stat-row">
  <div class="stat"><span class="v">{verdict(P['temporada_b'])}</span><span class="l">acierto de esta temporada frente a las tres anteriores</span></div>
  <div class="stat"><span class="v">{P['n_vivo']}</span><span class="l">partido{'s' if P['n_vivo'] != 1 else ''} con pronóstico publicado antes de jugarse{': aún pocos para sacar conclusiones' if few else ''}</span></div>
  {f'<div class="stat"><span class="v">{pct(T["acierto"])}</span><span class="l">de las previsiones concretas del analista se cumplieron ({T["n"]} en {T["partidos"]} partido{"s" if T["partidos"] != 1 else ""}; confianza media {pct(T["confianza"])})</span></div>' if T else ''}
</div>"""
    # gráfica: error por jornada con la referencia
    J = [j for j in P["jornadas"] if j["matchday"] is not None]
    svg = ""
    def chart(W, H, L, R, Tm, B, every):
        ys = [j["b"] for j in J] + [ref]
        lo, hi = min(ys) * 0.95, max(ys) * 1.05
        X = lambda i: L + (W - L - R) * i / (len(J) - 1)
        Y = lambda v: Tm + (H - Tm - B) * (1 - (v - lo) / (hi - lo))
        pts = " ".join(f"{X(i):.1f},{Y(j['b']):.1f}" for i, j in enumerate(J))
        ticks = np.linspace(lo, hi, 4)
        grid = "".join(f"<line x1='{L}' x2='{W - R}' y1='{Y(t):.1f}' y2='{Y(t):.1f}' class='g'/>"
                       f"<text x='{L - 6}' y='{Y(t) + 4:.1f}' text-anchor='end'>{f3(t)}</text>" for t in ticks)
        xl = "".join(f"<text x='{X(i):.1f}' y='{H - 10}' text-anchor='middle'>J{j['matchday']}</text>"
                     for i, j in enumerate(J) if i % every == 0 or i == len(J) - 1)
        dots = "".join(f"<g class='pt'><circle cx='{X(i):.1f}' cy='{Y(j['b']):.1f}' r='12' class='hit'/>"
                       f"<circle cx='{X(i):.1f}' cy='{Y(j['b']):.1f}' r='{5 if j['live'] else 4}' class='{'lv' if j['live'] else 'sm'}'/>"
                       f"<title>Jornada {j['matchday']}: error {f3(j['b'])} en {j['n']} partidos"
                       f"{(' (' + str(j['live']) + ' en vivo)') if j['live'] else ' (simulado)'}</title></g>" for i, j in enumerate(J))
        return (f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Error medio por jornada frente a la referencia de temporadas anteriores">{grid}'
                f'<line x1="{L}" x2="{W - R}" y1="{Y(ref):.1f}" y2="{Y(ref):.1f}" class="ref"/>'
                f'<polyline points="{pts}" class="ln"/>{dots}{xl}</svg>')
    if len(J) >= 2:
        svg = f"""<figure class="chart"><figcaption><b>Error medio por jornada · {e(P['temporada'])}</b>
  <span class="lg"><i class="s1"></i>Esta temporada <i class="s2"></i>Referencia {e(P['referencia'][0])} a {e(P['referencia'][-1])} <i class="s3"></i>Con partidos en vivo</span></figcaption>
<div class="ch-wide">{chart(640, 220, 44, 12, 14, 30, 1 if len(J) <= 20 else 2)}</div>
<div class="ch-narrow">{chart(340, 210, 40, 10, 12, 28, max(1, len(J) // 5))}</div>
<p class="note">Cuanto más abajo, menos se equivoca. La línea gris es lo habitual en las tres temporadas anteriores. Pasa el dedo o el ratón por un punto para ver la jornada.</p></figure>"""
    fam = "".join(
        f"<tr><td class='l'>{e(f['grupo'])}</td><td>{f3(f['ref'])}</td><td>{f3(f['temporada'])}</td>"
        f"<td>{f3(f['vivo'])}{(' <span class=nd>(' + _mil_p(f['n_vivo']) + ')</span>') if f['n_vivo'] else ''}</td>"
        f"<td class='l'>{('<span class=up>▲ mejor</span>' if f['temporada'] is not None and f['temporada'] < f['ref'] * 0.99 else '<span class=down>▼ peor</span>' if f['temporada'] is not None and f['temporada'] > f['ref'] * 1.01 else '<span class=nd>=</span>')}</td></tr>"
        for f in P["familias"])
    cal = "".join(
        f"<tr><td class='l'>{e(c['tramo'])}</td><td>{pct(c['pred'])}</td><td>{pct(c['real'])} <span class='nd'>({_mil_p(c['n'])})</span></td>"
        f"<td>{pct(c['real_vivo']) if c['n_vivo'] else '–'}{(' <span class=nd>(' + _mil_p(c['n_vivo']) + ')</span>') if c['n_vivo'] else ''}</td></tr>"
        for c in P["calibracion"])
    return f"""{tiles}{svg}
<details class="panel"><summary>Detalle técnico (error por mercado y calibración en tabla)</summary>
<div class="two">
  <div class="panel"><h3>Por tipo de mercado</h3><div class="tbl-wrap"><table><thead><tr><th class="l">Mercado</th><th>Referencia</th>
    <th>Esta temporada</th><th>En vivo (n)</th><th class="l">Tendencia</th></tr></thead><tbody>{fam}</tbody></table></div>
    <p class="note">Error medio (índice de Brier): cuanto más bajo, mejor. «Referencia» es la media de las tres temporadas anteriores.</p></div>
  <div class="panel"><h3>Cuando decimos X %, ¿se cumple X %?</h3><div class="tbl-wrap"><table><thead><tr><th class="l">Decimos</th><th>Media</th>
    <th>Se cumple (temporada)</th><th>En vivo</th></tr></thead><tbody>{cal}</tbody></table></div>
    <p class="note">Si lo que «se cumple» se parece a lo que decimos, los porcentajes son de fiar.</p></div>
</div></details>"""


PROFILE = {"1": "Muy conservadora", "2": "Conservadora", "3": "Equilibrada", "4": "Ambiciosa"}
PROFILE_TIPO = {"partido" + k: v for k, v in PROFILE.items()}


def combos_played_html(mid: str, matches: pd.DataFrame, p: pd.DataFrame | None = None) -> str:
    """Combinadas propuestas antes del partido (las del partido y las de varios partidos que lo incluían),
    con cada selección marcada como acertada o fallada y el resultado de la combinada. Con `p` (las filas ya
    elegidas) devuelve solo las tarjetas, sin el panel: es lo que usa la pestaña Interno."""
    import json as _json
    from .recap import pre_kickoff
    bare = p is not None
    if p is None:
        p = db.query("SELECT rowid AS rid, run_id, created_at, ptype, match_id, legs, odds, prob, result, profit FROM picks "
                     "WHERE kind='live' AND (ptype LIKE 'partido%' OR ptype LIKE 'combinada%') AND (match_id=? OR legs LIKE ?)",
                     (mid, f"%{mid}%"))
        if p.empty:
            return ""
        p["match_id"] = mid
        p = pre_kickoff(p, matches)
        if p.empty:
            return ""
        p = p[p.run_id == p.run_id.max()]
    info = matches.set_index("match_id")
    settled = {}
    leg_res = lambda l: _leg_result(l, info, settled)

    cards = []
    for x in p.sort_values("ptype").itertuples():
        legs = _json.loads(x.legs)
        multi = x.ptype.startswith("combinada")
        li = []
        for l in legs:
            r_ = leg_res(l)
            ic, cl = {"win": ("✓", "res-win"), "lose": ("✗", "res-lose"), "void": ("↺", "nd")}.get(r_, ("·", "nd"))
            who = (f"<small>{e(info.loc[l['match_id']].home)} – {e(info.loc[l['match_id']].away)}</small>"
                   if multi and l["match_id"] in info.index else "")
            hl, al_ = (info.loc[l["match_id"]].home, info.loc[l["match_id"]].away) if l["match_id"] in info.index else ("", "")
            li.append(f"<div class='leg'><span><span class='{cl}'>{ic}</span> {e(_leg_vis(l, hl, al_))}{who}</span>"
                      f"<span class='num'>{nivel_p(l['prob'])}</span></div>")
        res = x.result if isinstance(x.result, str) else None
        badge = ({"win": "<span class='chip ok'>Acertada</span>", "lose": "<span class='chip warn'>Fallada</span>",
                  "void": "<span class='chip'>Devuelta</span>"}.get(res, "<span class='chip'>Pendiente de otros partidos</span>"))
        gain = (f" · {'+' if x.profit > 0 else ''}{x.profit:.2f} u." if res in ("win", "lose") and x.profit == x.profit else "")
        cards.append(f"""<div class="combo"><div class="combo-head"><span class="eyebrow">{PROFILE.get(x.ptype[-1], x.ptype)}{' · varios partidos' if multi else ''}</span>{badge}</div>
  <div class="combo-head"><span class="big"><small>cuota </small>{_c(x.odds)}</span><span class="sub">{nivel_p(x.prob)}{gain}</span></div>{''.join(li)}</div>""")
    own = sum(1 for x in p.itertuples() if x.ptype.startswith("partido") and x.result == "win")
    n_own = sum(1 for x in p.itertuples() if x.ptype.startswith("partido") and x.result in ("win", "lose"))
    if bare:
        return f"<div class='sgp'>{''.join(cards)}</div>"
    head = f"<p class='note'>Combinadas del partido acertadas: <b>{own} de {n_own}</b>. Propuestas antes del inicio.</p>" if n_own else ""
    return f"<div class='panel'><h3>Combinadas propuestas</h3>{head}<div class='sgp'>{''.join(cards)}</div></div>"


def combos_interno_html(matches: pd.DataFrame) -> str:
    """Interno: cómo salieron las cuatro combinadas de cada partido (no se enseñan en la ficha del partido)."""
    lv = _live_picks(matches)
    if lv is None or lv.empty:
        return ""
    c = lv[lv.ptype.isin(list(PROFILE_TIPO)) & lv.result.isin(["win", "lose"])].copy()
    if c.empty:
        return ""
    f1 = lambda v: f"{v:.1f}".replace(".", ",")
    rows = ""
    for t, nom in PROFILE_TIPO.items():
        d = c[c.ptype == t]
        if d.empty:
            continue
        pr = float(d.profit.sum())
        rows += (f"<tr><td class='l'>{e(nom)}{' <span class=nd>(es «con más cuota»)</span>' if t == 'partido2' else ''}</td><td>{len(d)}</td>"
                 f"<td>{int((d.result == 'win').sum())} <span class='nd'>({f1(d.prob.sum())})</span></td><td>{_c(d.odds.mean())}</td>"
                 f"<td class='{'pos' if pr >= 0 else 'neg'}'>{_sg(pr)}</td></tr>")
    info = matches.set_index("match_id")
    orden = sorted(c.match_id.unique(), key=lambda m_: (info.loc[m_].date if m_ in info.index else pd.Timestamp(0)), reverse=True)
    lista = ""
    for mid in orden:
        if mid not in info.index:
            continue
        r_, d = info.loc[mid], c[c.match_id == mid].sort_values("ptype")
        marks = "".join(f"<span class='{'res-win' if x.result == 'win' else 'res-lose'}'>{'✓' if x.result == 'win' else '✗'}</span>"
                        for x in d.itertuples())
        lista += (f"<details class='ci-m'><summary><span class='ci-d'>{pd.Timestamp(r_.date):%d/%m}</span>"
                  f"<span class='ci-p'>{e(r_.home)} {int(r_.fthg)}-{int(r_.ftag)} {e(r_.away)}</span>"
                  f"<span class='ci-k'>{marks}</span><span class='ci-n'>{int((d.result == 'win').sum())} de {len(d)}</span></summary>"
                  f"{combos_played_html(mid, matches, d)}</details>")
    return f"""<section id="int-combinadas"><div class="sub-h"><h2>Las cuatro combinadas de cada partido</h2></div>
<p class="lead2">En cada partido calculamos cuatro combinadas, de la muy conservadora a la ambiciosa. Solo la conservadora se publica como recomendación («con más cuota»); las otras tres son estimaciones.
Aquí se ve si cada nivel acierta lo que promete. En la ficha del partido no salen.</p>
<div class="tbl-wrap"><table><thead><tr><th class="l">Nivel</th><th>Combinadas</th><th>Acertadas (esperábamos)</th><th>Cuota media</th><th>Ganancia (unidades)</th></tr></thead><tbody>{rows}</tbody></table></div>
<p class="note">Partido a partido, en el orden muy conservadora, conservadora, equilibrada y ambiciosa. Pulsa un partido para ver sus selecciones.</p>
<div class="ci-list">{lista}</div></section>"""


def clv_html() -> str:
    """¿Ventaja real sobre el mercado? Información frente al cierre de Pinnacle y CLV de las recomendaciones."""
    from . import clv
    try:
        I = clv.information("backtest", "ml")
        C = clv.picks_clv("backtest")
        L = clv.picks_clv("live")
    except Exception as ex:
        return f"<p class='note'>CLV no disponible ({e(str(ex))}).</p>"
    if not I:
        return ""
    c3 = lambda v: f"{v:.3f}".replace(".", ",")
    clv_m = 100 * C.get("clv_medio", 0)
    peor = I["brier_modelo"] > I["brier_cierre"]
    sigue = I["cierre_hacia_modelo"] > 0.55
    if peor and clv_m <= 0 and not sigue:
        lect = ("Con estos números no tenemos ventaja en el resultado ni en los goles: las casas aciertan más y, cuando "
                "discrepamos, la cuota no se mueve hacia nosotros más que por azar. Por eso en esos mercados el modelo se apoya casi "
                "del todo en las cuotas. Si hay margen, estará en córners, tarjetas o tiros, y para comprobarlo hacen falta cuotas reales.")
    elif clv_m > 0 and sigue:
        lect = ("Hay indicios de ventaja: cuando discrepamos, la cuota tiende a moverse hacia nosotros y las recomendaciones salen "
                "de media a mejor precio que el final. Hay que confirmarlo en vivo antes de fiarse.")
    else:
        lect = ("Los números no son concluyentes: unos apuntan a favor y otros en contra. Hasta que haya más partidos en vivo, "
                "conviene tratar las recomendaciones de 1X2 y goles con cautela.")
    live = (f"En vivo llevamos {L['n']} selecciones con cuota final: de media, {abs(100 * L['clv_medio']):.1f} % {'mejor' if L['clv_medio'] > 0 else 'peor'} que el cierre."
            if L.get("n") else "En vivo todavía no hay selecciones con cuota final para medirlo.")
    return f"""<div class="panel">
<div class="stat-row mini">
  <div class="stat"><span class="v">{'Las casas' if peor else 'Nosotros'}</span><span class="l">aciertan más el resultado (1 X 2), comparando nuestros porcentajes con las cuotas finales en {_mil_p(I['n'])} partidos</span></div>
  <div class="stat"><span class="v">{pct(I['cierre_hacia_modelo'])}</span><span class="l">de las veces que discrepábamos en más de 5 puntos, la cuota acabó moviéndose hacia nosotros (50 % sería azar)</span></div>
  <div class="stat"><span class="v">{_sg(clv_m, 1, ' %')}</span><span class="l">de media, la cuota de nuestras recomendaciones frente a la cuota final de las casas ({_mil_p(C.get('n', 0))} apuestas de resultado y goles; en negativo, la cuota empeoró después)</span></div>
</div>
<p class="an-p"><b>Lectura:</b> {lect} {live}</p></div>"""


def cronica_html(r) -> str:
    """Crónica del analista: cómo pensábamos que sería el partido y cómo fue (lectura global, no solo datos)."""
    from . import analyst
    c = analyst.load_cronica(r.match_id)
    if not c:
        return ""
    v = {"acertada": ("v2", "La previa acertó en lo principal"), "parcial": ("v1", "La previa acertó a medias"),
         "errada": ("v0", "La previa no acertó")}.get(c.get("veredicto"), ("v1", ""))
    li = lambda xs, ic, cl: "".join(f"<li class='{cl}'><span class='ri'>{ic}</span><div><p>{e(x)}</p></div></li>" for x in xs or [])
    return f"""<div class="panel cronica"><h3>Lo previsto y lo que pasó</h3>
  {f'<!--INT--><p class="verdict {v[0]}"><b>{v[1]}</b></p><!--/INT-->' if v[1] else ''}
  {_md(c.get("cronica", ""), (r.home, r.away))}
  {('<h4 class="an-h">Se cumplió</h4><ul class="reading">' + li(c.get('acertamos'), '✓', 'v2') + '</ul>') if c.get('acertamos') else ''}
  {('<h4 class="an-h">No se cumplió</h4><ul class="reading">' + li(c.get('fallamos'), '✗', 'v0') + '</ul>') if c.get('fallamos') else ''}
</div>"""


_LECT_MEMO: dict = {}


def lectura_memo(match_id: str):
    """La lectura del último partido pedido: la ficha la usa en su columna, en «El partido en 30 segundos» y en «Cómo puede ir»,
    y las tres tienen que enseñar las mismas cifras (y calcularla una vez)."""
    from . import lectura as LE
    if _LECT_MEMO.get("id") != match_id:
        _LECT_MEMO.clear()
        _LECT_MEMO["L"] = LE.lectura(match_id)
        _LECT_MEMO["id"] = match_id
    return _LECT_MEMO["L"]


def _hay_frases(mid: str) -> bool:
    """¿La lectura del partido da frases de resumen? (con ellas, el texto de «La actualidad» no repite al de «El partido en 30 segundos»)"""
    from . import lectura as LE
    L = lectura_memo(mid)
    return bool(L and LE.resumen(L))


def lectura_html(match_id: str, played: bool = False, partes: bool = False, pg=None, tiros=None):
    """Pestaña «Lectura»: los dos equipos por momentos del juego frente a la liga, dónde se decide, guion y qué
    vigilar (motor futbol/lectura.py). En los jugados, además, la lectura frente a lo que pasó."""
    from . import lectura as LE
    try:
        L = lectura_memo(match_id)
    except Exception as ex:
        return f"<p class='note'>Lectura no disponible ({e(str(ex))}).</p>"
    if not L:
        msg = "<p class='note'>Aún no hay suficientes partidos de los dos equipos para comparar cómo juegan.</p>"
        return {"ev": "", "momentos": "", "cruces": "", "guion": "", "nota": msg} if partes else msg
    na, nb = L["home"], L["away"]
    # 21/12/2026 (aprobado, P16): fuera lo que ya compara «A favor y en contra» con la liga (posesión, tiros, fueras de juego,
    # córners); se queda lo que solo tiene este bloque
    KEY = {"ataque": ["pct_largo", "xg_tiro", "pct_centro", "pct_filtrado"],
           "defensa": ["xg_c", "pct_faltas_alto", "cabeza_c"],
           "transicion_of": ["tiros_contra"], "transicion_def": ["tiros_contra_c"], "abp": ["xg_abp", "tiros_abp_c"]}
    MALO = {"tiros_c", "xg_c", "xg_tiro_c", "cabeza_c", "tiros_contra_c", "tiros_abp_c", "ppda"}

    def fmt(col, v):
        if v is None or v != v:
            return "–"
        if col.startswith("pct_") or col == "precision":
            return f"{100 * v:.0f} %"
        if col == "posesion":
            return f"{v:.0f} %"
        return f"{v:.2f}" if col.startswith("xg") else f"{v:.1f}"

    def bar(col, p, lado):
        if p != p:
            return f"<span class='lx-b {lado}'></span>"
        cls = ("bad" if (col in MALO and p >= .7) or (col not in MALO and p <= .3) else
               "good" if (col in MALO and p <= .3) or (col not in MALO and p >= .7) else "mid")
        return f"<span class='lx-b {lado}'><i class='{cls}' style='width:{max(4, 100 * p):.0f}%'></i></span>"

    blocks = []
    for mo, titulo in LE.MOMENTOS.items():
        ha = {x["col"]: x for x in L["perfiles"][na][mo]}
        aw = {x["col"]: x for x in L["perfiles"][nb][mo]}
        rows = ""
        for col in KEY.get(mo, []):
            if col not in ha:
                continue
            x, y = ha[col], aw[col]
            if x["pct"] != x["pct"] and y["pct"] != y["pct"]:   # sin referencia de la liga (Segunda: balón largo)
                continue
            rows += (f"<div class='lx-r'><span class='lx-v'>{fmt(col, x['valor'])}<small>{LE.nivel(x['pct'])}</small></span>{bar(col, x['pct'], 'h')}"
                     f"<span class='lx-n'>{e(x['nombre'])}</span>{bar(col, y['pct'], 'a')}"
                     f"<span class='lx-v a'>{fmt(col, y['valor'])}<small>{LE.nivel(y['pct'])}</small></span></div>")
        if rows:
            blocks.append(f"<div class='lx-m'><h4>{e(titulo)}</h4>{rows}</div>")
    est = ""
    for nm in (na, nb):
        E_ = L["perfiles"][nm]["_estado"]
        sx = L["perfiles"][nm]["_suerte"]["goles_vs_xg"]   # NaN: sin narración en sus últimos partidos (Segunda)
        if sx == sx and all(E_.get(k) == E_.get(k) for k in ("t90_gan", "t90_emp", "t90_per")):
            est += (f"<div class='lx-st'><b>{e(nm)}</b><span>tiros cada 90 minutos: ganando <em>{fmt('x', E_['t90_gan'])}</em> · empatando "
                    f"<em>{fmt('x', E_['t90_emp'])}</em> · perdiendo <em>{fmt('x', E_['t90_per'])}</em></span></div>")
    cx = "".join(f"<li><span class='lx-tag'>{e(LE.MOMENTOS[c['momento']])}</span>{e(c.get('pub') or c['texto'])}</li>" for c in L["cruces"])
    g = L["guion"]
    def cond_bar(x):
        c = x.get("cond")
        if not c:
            return ""
        h = x.get("lado") == "h" if x.get("lado") else x["k"].endswith(na)
        segs = [("gana " + (na if h else nb), c["1"] if h else c["2"], "w"), ("empate", c["X"], "d"),
                ("remonta " + (nb if h else na), c["2"] if h else c["1"], "l")]
        # 20/12/2026 (C11): la barra lleva su rótulo («Si marca primero: gana 72 %, empata 20 %, pierde 8 %»), con los tres sumando 100
        q3 = pct3([v for _, v, _ in segs])
        rot = f"<small class='lx-cbt'>Si marca primero: gana {q3[0]} %, empata {q3[1]} %, pierde {q3[2]} %</small>"
        # 21/12/2026: las cifras de dentro de la barra son las mismas del rótulo (con el reparto que suma 100), no otro redondeo
        return ("<span class='lx-cbw'>" + rot + "<span class='lx-cb'>" + "".join(f"<i class='{k}' style='width:{100 * v:.1f}%' title='{e(t)}: {q} %'>"
                                                  f"{f'{q}%' if v >= .12 else ''}</i>" for (t, v, k), q in zip(segs, q3)) + "</span></span>")
    # «Marca primero» y «Sin goles» con las cifras del mercado «Primer gol» cuando se conocen (las mismas que «El partido en 30 segundos»)
    def _pesc(x):
        if pg and all(v == v for v in pg):
            if x["k"].startswith("Marca primero") and x.get("lado") in ("h", "a"):
                return pg[0] if x["lado"] == "h" else pg[1]
            if x["k"] == "Sin goles":
                return pg[2]
        return x["p"]
    esc = "".join(f"<div class='lx-e'><span class='lx-ep'><i style='width:{100 * _pesc(x):.0f}%'></i></span><b>{e(x['k'])} · {100 * _pesc(x):.0f} %</b>"
                  f"<small>{e(x.get('pub') or x['texto'])}</small>{cond_bar(x)}</div>" for x in g["escenarios"])
    _t1 = lambda v: f"{v:.1f}".replace(".", ",")
    # en un partido jugado, los tiros esperados que se guardaron antes (los mismos de la tabla «Lo previsto y lo real»)
    _ta, _tb = g["tiros_a"], g["tiros_b"]
    if tiros and all(v is not None and v == v for v in tiros):
        _ta, _tb = float(tiros[0]), float(tiros[1])
    arr = (f"<p class='lx-a'>Posesión esperada {e(nombres.del_(na))}: <b>{g['posesion_a']:.0f} %</b> · tiros esperados: "
           f"<b>{_t1(_ta)}</b> {e(nombres.del_(na))} y <b>{_t1(_tb)}</b> {e(nombres.del_(nb))}</p>") if g["posesion_a"] == g["posesion_a"] else ""
    vig = "".join(f"<span class='lx-chip'>{e(v)}</span>" for v in L["vigilar"])
    ev_html = ""
    if played:
        try:
            ev = LE.evaluate(match_id, L)
        except Exception:
            ev = None
        if ev and ev["puntos"]:
            li = "".join(f"<li class='{'ok' if p['ok'] else 'ko'}'><span>{'✓' if p['ok'] else '✗'}</span>{e(_punto_vis(p['punto'], na, nb))} <small>· real: {e(_re0(p['real']))}</small></li>"
                         for p in ev["puntos"])
            esp_ = sum(p.get("p", 0.6) for p in ev["puntos"])
            # la lista de puntos con ✓/✗ y su recuento, solo en la versión interna: la pública da el veredicto en palabras
            ev_html = (f"<!--INT--><div class='panel lx-ev'><h3>Lo que esperábamos y lo que pasó · {sum(p['ok'] for p in ev['puntos'])} de {len(ev['puntos'])}"
                       f" <span class='nd'>(esperábamos {f'{esp_:.1f}'.replace('.', ',')})</span></h3>"
                       f"<ul>{li}</ul><p class='note'>Se puntúa cómo se jugó el partido, no el resultado. "
                       f"Un partido por debajo de lo esperado puede ser azar; muchos seguidos, no.</p></div><!--/INT-->")
    P = {"ev": ev_html,
         "momentos": (f"<div class='panel lx'><h3>Los dos equipos, momento a momento</h3>"
                      f"<div class='lx-hd'><b>{e(na)}</b><span>comparado con la liga</span><b>{e(nb)}</b></div>{''.join(blocks)}"
                      f"{f'<h4 class=an-h>Según el marcador</h4>{est}' if est else ''}</div>"),
         "cruces": (f"<div class='panel'><h3>Dónde se decide</h3><ul class='lx-cx'>{cx}</ul></div>" if cx else
                    "<div class='panel'><h3>Dónde se decide</h3><p class='note'>Ninguno ataca justo por donde sufre el otro.</p></div>"),
         "guion": f"<div class='panel'><h3>Cómo puede ir el partido</h3>{arr}{esc}{f'<div class=lx-vg><b>Qué vigilar</b>{vig}</div>' if vig else ''}</div>",
         "nota": ("<p class='note'>Sale de los últimos partidos de cada equipo, con más peso para los recientes.</p>")}
    # piezas sueltas para la pestaña Análisis (recorrido de arriba abajo)
    P["L"] = L
    _na_, _nb_ = L["perfiles"][na].get("_n"), L["perfiles"][nb].get("_n")
    # 20/12/2026 (C2): de qué partidos sale la comparación, en la entradilla
    _base = ("" if not (_na_ and _nb_) else
             f"<p class='lx-base'>En sus últimos {_na_ if _na_ == _nb_ else f'{_na_} y {_nb_}'} partidos, frente a la media de la liga; los más recientes pesan más.</p>")
    _cjb = _cj.html_bloque(L, na, nb)   # 21/12/2026 (opción C): dos bloques y un selector común; con menos de tres aspectos, como antes
    if _cjb:
        P["momentos_body"] = f"{_base}{_cjb}"
    elif not blocks:      # 21/12/2026: sin cifras que comparar (Segunda sin narración), el bloque no sale: ni vacío ni con su etiqueta
        P["momentos_body"] = ""
        P["momentos"] = ""
    else:
        P["momentos_body"] = (f"{_base}<div class='lx'><div class='lx-hd'><b>{e(na)}</b><span>comparado con la liga</span><b>{e(nb)}</b></div>"
                              "<p class='lx-ley'><span class='lx-k'><i class='good'></i>Mejor que la media de la liga</span><span class='lx-k'><i class='mid'></i>En la media</span><span class='lx-k'><i class='bad'></i>Peor</span></p>"   # leyenda (14/12/2026)
                              f"{''.join(blocks)}</div>" + (f"<div class='axc-st'><h4 class='an-h'>Según el marcador</h4>{est}</div>" if est else ""))
    # 20/12/2026, orden nuevo de la ficha, aprobado por el usuario: las tarjetas pueden salir cortas (sin el párrafo), porque el
    # texto de la previa va debajo de cada sección
    for _sf, _corto in (("", False), ("_corto", True)):
        P["cruces_cards" + _sf] = "".join(
            f"<div class='cx-c'><span class='lx-tag'>{e(LE.MOMENTOS[c['momento']])}</span>{'' if _corto else '<p>' + e(c.get('pub') or c['texto']) + '</p>'}"
            f"<span class='cx-f' title='Fuerza del choque'><i style='width:{100 * min(1, c.get('fuerza', 0)):.0f}%'></i></span>"
            + (f"<small>Atento a: <b>{e(c['vigilar'])}</b></small>" if c.get("vigilar") else "") + "</div>" for c in L["cruces"])
        P["escenarios_cards" + _sf] = "".join(
            f"<div class='es-c'><b class='es-p'>{100 * _pesc(x):.0f} %</b><h4>{e(x['k'])}</h4>{cond_bar(x)}{'' if _corto else '<p>' + e(x.get('pub') or x['texto']) + '</p>'}</div>"
            for x in g["escenarios"])
    P["vigilar"] = vig
    if partes:
        return P
    return P["ev"] + P["momentos"] + P["cruces"] + P["guion"] + P["nota"]


def _previa_secciones(md: str) -> dict:
    """Parte la previa del analista por sus títulos (## …) y la reparte en planteamiento, bajas, claves y fallos."""
    import re as _re
    raw, cur = {}, "_"
    for line in (md or "").splitlines():
        m_ = _re.match(r"^##\s+(.+)$", line.strip())
        if m_:
            cur = m_.group(1).strip()
            raw.setdefault(cur, "")
        else:
            raw[cur] = raw.get(cur, "") + line + "\n"
    out = {"lectura": "", "plan": "", "bajas": "", "claves": "", "fallar": ""}
    for k, v in raw.items():
        v = v.strip()
        if not v:
            continue
        kl = k.lower()
        dst = ("lectura" if kl.startswith("la lectura") else
               "plan" if kl.startswith(("planteamiento", "once confirmado", "la actualidad")) else "bajas" if kl.startswith("bajas")
               else "fallar" if "fallar" in kl else "claves")
        out[dst] += (f"## {k}\n" if dst == "claves" and k != "_" and not kl.startswith("claves") else "") + v + "\n\n"
    return out


_PS_CACHE: dict = {}


def notas_partido(r) -> dict:
    """La nota de cada jugador que jugó (c9 y W7, aprobados el 18/12/2026): {jugador: {"team", "nota", "cifras", "cl"}}.
    Una nota sencilla y abierta: 6 de partida; goles, asistencias, tiros a puerta, pases clave —solo con narración, en
    Primera—, paradas y portería a cero suman; los goles encajados y las tarjetas restan; un poco más si su equipo gana.
    Entre 4 y 10; con menos de 30 minutos y sin gol ni asistencia, 6,4 como mucho."""
    if "ps" not in _PS_CACHE:
        try:
            _PS_CACHE["ps"] = db.load_table("player_stats")
            sh = db.load_table("pbp_shots") if not config.SEGUNDA else pd.DataFrame()
            _PS_CACHE["kp"] = (sh.dropna(subset=["asistente"]).groupby(["match_id", "asistente"]).size().to_dict()
                               if len(sh) and "asistente" in sh else {})
            _PS_CACHE["kpm"] = set(sh.match_id) if len(sh) else set()
        except Exception:
            _PS_CACHE["ps"], _PS_CACHE["kp"], _PS_CACHE["kpm"] = pd.DataFrame(), {}, set()
    ps = _PS_CACHE["ps"]
    if ps.empty or r.fthg != r.fthg:
        return {}
    x = ps[(ps.match_id == r.match_id) & (ps.minutes.fillna(0) > 0)]
    gh, ga = int(r.fthg), int(r.ftag)
    out = {}
    for p in x.itertuples():
        f = lambda v: 0 if v != v or v is None else float(v)
        g, a, sot, sv = f(p.totalGoals), f(p.goalAssists), f(p.shotsOnTarget), f(p.saves)
        kp = _PS_CACHE["kp"].get((r.match_id, p.player), 0) if r.match_id in _PS_CACHE["kpm"] else None
        gk = str(p.pos or "").upper().startswith("G")
        dfc = str(p.pos or "").upper()[:1] == "D" or str(p.pos or "").upper() in ("CB", "LB", "RB")
        enc = ga if p.side == "home" else gh
        mio, suyo = (gh, ga) if p.side == "home" else (ga, gh)
        cero = enc == 0 and f(p.minutes) >= 60
        nota = 6.0 + 1.0 * g + 0.7 * a + 0.25 * max(0, sot - g) + 0.2 * max(0, (kp or 0) - a)
        if gk:
            nota += 0.3 * sv - 0.3 * enc + (0.8 if cero else 0)
        elif dfc and cero:
            nota += 0.4
        nota += 0.3 if mio > suyo else (0.1 if mio == suyo else 0)
        nota -= 0.2 * f(p.yellowCards) + 1.0 * f(p.redCards)
        if f(p.minutes) < 30 and not (g or a):
            nota = min(nota, 6.4)
        nota = max(4.0, min(10.0, nota))
        cifras = []
        if g: cifras.append(f"{int(g)} {'gol' if g == 1 else 'goles'}")
        if a: cifras.append(f"{int(a)} {'asistencia' if a == 1 else 'asistencias'}")
        if gk and sv: cifras.append(f"{int(sv)} {'parada' if sv == 1 else 'paradas'}")
        if gk and cero: cifras.append("portería a cero")
        if f(p.totalShots) and not gk: cifras.append(f"{int(f(p.totalShots))} {'tiro' if f(p.totalShots) == 1 else 'tiros'}")
        if kp: cifras.append(f"{int(kp)} {'pase clave' if kp == 1 else 'pases clave'}")
        out[p.player] = {"team": p.team, "nota": round(nota, 1), "cifras": cifras[:4], "cl": (nota, g, a, sot, f(p.minutes)),
                         "pid": p.player_id}
    return out


def mejor_partido(r) -> dict | None:
    """El mejor del partido (c9, aprobado el 18/12/2026): el de mejor nota (`notas_partido`)."""
    N_ = notas_partido(r)
    if not N_:
        return None
    k = max(N_, key=lambda n: N_[n]["cl"])
    return {"player": k, "team": N_[k]["team"], "nota": N_[k]["nota"], "cifras": N_[k]["cifras"]}


def mejor_html(r) -> str:
    """La tarjeta del mejor del partido: anillo con la nota, nombre pulsable y sus cifras."""
    from . import crests
    m = mejor_partido(r)
    if not m or m["nota"] < 6.5:
        return ""
    n = f"{m['nota']:.1f}".replace(".", ",")
    chips = "".join(f"<span>{e(c)}</span>" for c in m["cifras"])
    return (f"<div class='mjp' style='--p:{m['nota'] * 10:.0f}%' title='Nota de Al Segundo Palo con goles, asistencias, tiros a puerta, "
            f"pases clave, paradas y el resultado'><div class='mjp-an'><span>{n}</span></div>"
            f"<div class='mjp-tx'><small>El mejor del partido</small><b>{jl(m['player'], m['team'])}</b>"
            f"<em>{crests.img(m['team'], 16)}{e(nombres.corto(m['team']))}</em>"
            f"{f'<div class=mjp-cf>{chips}</div>' if chips else ''}</div></div>")


def _cap(n, titulo: str, body: str, cls: str = "") -> str:
    """Capítulo a todo el ancho con su número y su título (sin número: el resumen de arriba)."""
    num = f"<span class='axc-n'>{n}</span>" if n not in (None, "", "›") else ""
    return (f"<section class='axc {cls}'><header class='axc-h'>{num}<h3>{e(titulo)}</h3></header>"
            f"{body}</section>")


def _vinetas(frases: list[str]) -> str:
    """Resumen en viñetas, una idea por línea."""
    return "<ul class='ax-bul'>" + "".join(f"<li>{_re_bold(e(x))}</li>" for x in frases if x.strip()) + "</ul>"


def _frases(md: str) -> list[str]:
    """Frases de un texto en Markdown (para pasarlo a viñetas)."""
    import re as _re
    t = " ".join(l.strip().lstrip("-*0123456789. ") for l in (md or "").splitlines() if l.strip() and not l.startswith("#"))
    return [x.strip() for x in _re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ¿¡«])", t) if x.strip()]


def resumen_jugado_html(r, d, sc_, lu: str, rec: str = "", pc: str = "") -> str:
    """Resumen de un partido jugado, de arriba abajo (orden del 21/12/2026, aprobado, P20): cómo fue → la línea del partido →
    el partido en cifras → los onces → nuestra recomendación → cómo llegaban → la prensa. «Lo que no esperábamos» y «Previsto y real»
    van al final de la pestaña Crónica y análisis."""
    out = []
    cf = como_fue_html(r, bare=True)
    vid = video_html(r) if sc_ else ""
    mv = mejor_html(r) if sc_ else ""   # el mejor del partido (c9, 18/12/2026), al final de «Cómo fue»
    if cf and vid:      # el texto y, al lado (debajo en el móvil), el vídeo
        out.append(_cap("›", "Cómo fue", f"<div class='vc-dos'><div class='vc-txt'>{cf}{mv}</div>{vid}</div>", "ax-hero"))
    elif cf or vid or mv:     # 20/12/2026 (C18): sin crónica todavía, el vídeo va a todo el ancho (antes, medio bloque en blanco)
        if vid and mv and not cf:   # 21/12/2026: con «El mejor del partido», este al lado del vídeo
            out.append(_cap("›", "Cómo fue", f"<div class='vc-dos'><div class='vc-txt'>{mv}</div>{vid}</div>", "ax-hero"))
        else:
            out.append(_cap("›", "Cómo fue", f"{cf}{f'<div class=vc-solo>{vid}</div>' if vid and not cf else vid}{mv}", "ax-hero"))
    n = 1
    if pc:     # 21/12/2026 (boceto C, aprobado): la línea, las cifras y los onces, en un solo bloque «El partido»
        out.append(_pcm.seccion(_sys.modules[__name__], pc, r.match_id, n)); n += 1
    else:
        rt = _fx.linea_html(r, incidencias(r.match_id), jl) if sc_ else ""   # la línea del partido (14/12/2026)
        if rt:
            out.append(_cap(n, "La línea del partido", rt)); n += 1
        ms = match_stats_html(r, bare=True) if sc_ else ""
        if ms:
            out.append(_cap(n, "El partido en cifras", f"<div class='cmp-grid'>{cmp_head(r.home, r.away)}{ms}</div>")); n += 1
        out.append(_cap(n, "Los onces", lu, "ax-lu")); n += 1
    if rec:
        out.append(_cap(n, "Nuestra recomendación", rec, "ax-rec")); n += 1
    # 20/12/2026, mismo patrón que la ficha sin jugar: «Cómo llegaban» a la vista y la prensa en su propio bloque, al final,
    # con las primeras noticias abiertas y «Ver todas las noticias de la semana» plegado
    lg = llegan_html(r.home, r.away, r.date, bare=True)
    if lg:
        out.append(_cap(n, "Cómo llegaban", lg)); n += 1
    pr = press_html(r.home, r.away, 4, por_equipo=True, mas=news_html(r), bare=True)
    if pr:
        out.append(_cap(n, "En la prensa esa semana", pr))
    return "<div class='ax'>" + "".join(out) + "</div>"


def _kpi(lab: str, a, b, fmt, home: str, away: str, nota: str = "") -> str:
    """Baldosa «uno contra otro»: los dos números y una barra repartida."""
    if a is None or b is None or a != a or b != b or (a + b) <= 0:
        return ""
    wa = 100 * a / (a + b)
    return (f"<div class='kp'><span class='kp-l'>{e(lab)}</span><div class='kp-v'><b>{fmt(a)}</b><b>{fmt(b)}</b></div>"
            f"<span class='kp-b'><i class='h' style='width:{wa:.0f}%'></i><i class='a' style='width:{100 - wa:.0f}%'></i></span>"
            f"<div class='kp-t'><span>{e(home)}</span><span>{e(away)}</span></div>{f'<small>{e(nota)}</small>' if nota else ''}</div>")


def _hay_momentos(match_id: str) -> bool:
    """¿Sale el bloque «Cómo juega cada uno» de este partido? (si no, tampoco su etiqueta en la columna)"""
    try:
        L = lectura_memo(match_id)
        if not L:
            return False
        if _cj.html_bloque(L, L["home"], L["away"]):
            return True
        return bool((lectura_html(match_id, partes=True) or {}).get("momentos_body"))
    except Exception:
        return True


def _fx_col(r, hour, x) -> str:
    """La columna de la lectura junto al Análisis (13/12/2026); si falla, el Análisis sale como antes."""
    from . import fichas_extra as _fx
    x = {**x, "sin_juego": not _hay_momentos(r.match_id)}
    try:
        return _fx.columna_html(r, hour, x)
    except Exception as ex:
        print(f"[aviso] columna ({r.home}-{r.away}): {ex}")
        return ""


def analisis_html(r, doc, au, an, xi, src, fm_xi, lh, la, bajas: list | None = None, pg=None, E_ext: dict | None = None, ps: list | None = None) -> str:
    """Pestaña Análisis de un partido por jugar, contada de arriba abajo (orden del 20/12/2026, sin «La actualidad» desde el 21/12):
    dónde se decide → cómo puede ir → dónde puede fallar → lo que esperamos → cómo juega cada uno → los onces → a favor y en contra."""
    LX = lectura_html(r.match_id, partes=True, pg=pg)
    L = LX.get("L")
    S = _previa_secciones((doc or {}).get("previa", ""))
    home, away = r.home, r.away
    f1 = lambda v: f"{v:.1f}".replace(".", ",")
    f2 = lambda v: f"{v:.2f}".replace(".", ",")
    cap = lambda n, t, q, body, cls="": _cap(n, t, body, cls)
    out = []
    # 20/12/2026, orden nuevo de la ficha, aprobado por el usuario: Dónde se decide → Cómo puede ir → Dónde puede
    # fallar → Lo que esperamos → Cómo juega cada uno → Los onces → A favor y en contra. Todo abierto; las cifras de «El partido
    # en 30 segundos» pasan a «Lo que esperamos» y sus tres frases y las noticias, al Resumen. 21/12/2026 (aprobado): «La actualidad»
    # sale de aquí; su texto va en «Cómo llegan» del Resumen (las cajitas de árbitro, descanso y viaje ya están en la cabecera).
    kp = ""
    if L:
        g = L["guion"]; E = g.get("esperado", {}); F = (g.get("flujo") or {}).get("S", {})
        pa = g.get("posesion_a")
        kp += _kpi("Balón", pa, (100 - pa) if pa == pa else None, lambda v: f"{v:.0f} %", home, away)
        for col, lab, fm in (("tiros", "Tiros esperados", f1), ("xg", "Peligro esperado (xG)", f2), ("corners", "Córners esperados", f1)):
            kp += _kpi(lab, E.get(home, {}).get(col), E.get(away, {}).get(col), fm, home, away)
        # 13/12/2026: las cifras del mercado «Primer gol» de Todos los mercados (antes salían las de la lectura y no
        # cuadraban: 82 % aquí y 79 % allí); si no está el mercado, las de la lectura
        # 20/12/2026 (C4): «Marca primero» ya sale en «Cómo puede ir», en esta misma pestaña; la quinta cifra son los tiros a puerta
        # esperados (los mismos que «Cifras previstas» de Todos los mercados)
        _ev = E_ext or {}
        _rg = {x["nombre"]: x for x in (ps or []) if x.get("tipo") == "rango"}
        _sot = []
        for _k, _n in (("hst", "Tiros a puerta del local"), ("ast", "Tiros a puerta del visitante")):
            _v = _ev.get(_k)
            if _v is None or _v != _v:
                _v = (_rg.get(_n) or {}).get("media")
            _sot.append(_v)
        kp += _kpi("Tiros a puerta esperados", _sot[0], _sot[1], f1, home, away)
    # el texto de la previa de «Dónde se decide» y de «Cómo puede ir», que antes iba junto en «Lo importante»
    import re as _re
    partes, cur = {}, None
    for ln in (S["claves"] or "").splitlines():
        m_ = _re.match(r"^##\s+(.+)$", ln.strip())
        if m_:
            cur = m_.group(1).strip().lower(); partes[cur] = ""
        elif cur is not None:
            partes[cur] += ln + "\n"
    pt = lambda ini: next((v for k_, v in partes.items() if k_.startswith(ini) and v.strip()), "")
    t_dec, t_ir = pt("dónde se decide"), pt("cómo puede ir")
    claves_t = lambda t: f"<div class='ax-claves' style='margin-top:18px'>{_md(t, (home, away))}</div>" if t else ""
    n = 0
    # 1 · dónde se decide
    if L:
        cards = LX.get("cruces_cards_corto" if t_dec else "cruces_cards")
        body = (f"<div class='cx-grid'>{cards}</div>" if cards else "<p class='note'>Ninguno ataca justo por donde sufre el otro.</p>")
        n += 1
        out.append(cap(n, "Dónde se decide", "", body + claves_t(t_dec)))
    # 2 · cómo puede ir
    if L and LX.get("escenarios_cards"):
        vig = f"<div class='lx-vg'><b>Qué vigilar en directo</b>{LX['vigilar']}</div>" if LX.get("vigilar") else ""
        n += 1
        out.append(cap(n, "Cómo puede ir", "", f"<div class='es-grid'>{LX['escenarios_cards_corto' if t_ir else 'escenarios_cards']}</div>{vig}{claves_t(t_ir)}"))
    # 3 · dónde puede fallar
    if doc and S["fallar"]:
        n += 1
        out.append(cap(n, "Dónde puede fallar", "", f"<div class='ax-fallar'>{_md(S['fallar'], (home, away))}</div>"))
    # 4 · lo que esperamos: las cinco cifras y, debajo, las tesis
    if doc:
        res_ = {int(x.n): x for x in au.itertuples()} if au is not None and not au.empty else {}
        tes = ""
        for i, t in enumerate(doc.get("tesis", []), 1):
            x = res_.get(i)
            st = getattr(x, "estado", "")
            mark = {"acierto": "✓", "fallo": "✗", "anulada": "↺"}.get(st, "")
            tes += (f"<div class='ts-c {st}'><span class='ts-p'>{pct(t['confianza'])}</span><span class='ts-b'><i style='width:{100 * t['confianza']:.0f}%'></i></span>"
                    f"<p>{_tesis_html(t['texto'])}{f' <b>{mark}</b>' if mark else ''}</p></div>")
        body = (f"<div class='kp-row' style='margin-bottom:18px'>{kp}</div>" if kp else "") + (f"<div class='ts-grid'>{tes}</div>" if tes else "")
        n += 1
        out.append(cap(n, "Lo que esperamos", "", body))
    else:
        n += 1
        out.append(cap(n, "Lo que esperamos", "", (f"<div class='kp-row' style='margin-bottom:18px'>{kp}</div>" if kp else "")
                       + "<p class='note'>La previa sale la semana del partido.</p>"))
    # 5 · cómo juega cada uno
    if L and LX.get("momentos_body"):
        n += 1
        out.append(cap(n, "Cómo juega cada uno", "", LX["momentos_body"]))
    # 6 · los onces (las bajas ya están en el Resumen)
    if xi:
        left = f"<div class='ax-pitch'><h4 class='an-h'>{e(src)}</h4>{pitch_svg(an, xi, home, away, fm_xi)}</div>"
        right = f"<h4 class='an-h'>Duelos por banda</h4>{duels_html(an, xi, home, away)}"
        n += 1
        out.append(cap(n, "Los onces", "", f"<div class='ax-xi'>{left}<div class='ax-duel'>{right}</div></div>", "ax-lu"))
    # 7 · a favor y en contra
    _ea = _af.espejo_html(home, away)   # A «Espejo» (19/12/2026): lo que hace y lo que concede cada uno
    if _ea:
        n += 1
        out.append(cap(n, "A favor y en contra", "", _ea, "ax-af"))
    return "<div class='ax'>" + "".join(out) + "</div>"


def lectura_temporada_html() -> str:
    """Vista «Lectura»: cómo de bien leemos los partidos esta temporada (no el resultado: cómo se juegan)."""
    from . import lectura as LE
    m = MATCHES_REF.get("m")
    if m is None:
        return ""
    season = m[m.played].season.max()
    try:
        D = LE.season_scores(season)
    except Exception as ex:
        return f"<p class='note'>No disponible ({e(str(ex))}).</p>"
    if D is None or D.empty:
        return "<p class='note'>Aún no hay partidos leídos esta temporada.</p>"
    nota = D.ok.mean()
    if "p" not in D:
        D["p"] = np.nan
    D["p"] = D.p.fillna(0.6)
    esp = D.p.mean()
    per = D.groupby("match_id").agg(ok=("ok", "mean"), p=("p", "mean"))
    dif = 100 * (nota - esp)
    tiles = (f"<div><b>{int(D.ok.sum())}<small>/{len(D)}</small></b><span>puntos de lectura cumplidos</span></div>"
             f"<div><b>{100 * nota:.0f} %</b><span>nota de la temporada · esperábamos {100 * esp:.0f} %</span></div>"
             f"<div><b class='{'pos' if dif >= 0 else 'neg'}'>{_sg(dif, 0)}</b><span>puntos sobre lo esperado</span></div>"
             f"<div><b>{(per.ok >= per.p).mean() * 100:.0f} %</b><span>partidos leídos igual o mejor de lo esperado</span></div>")
    j = D.groupby("matchday").agg(v=("ok", "mean"), p=("p", "mean"), n=("ok", "count"))
    bars = "".join(f"<div class='lt-b' title='Jornada {int(k)}: {100 * x.v:.0f} % ({int(x.n)} puntos; esperábamos {100 * x.p:.0f} %)'>"
                   f"<i style='height:{100 * x.v:.0f}%'></i><u style='bottom:{100 * x.p:.0f}%'></u>"
                   f"<em>{100 * x.v:.0f}</em><small>J{int(k)}</small></div>" for k, x in j.iterrows())
    t = D.groupby("tipo").agg(v=("ok", "mean"), p=("p", "mean"), n=("ok", "count"))
    t["d"] = t.v - t.p
    t = t.sort_values("d", ascending=False)
    rows = "".join(f"<div class='lt-t'><span>{e(k.capitalize())}</span><span class='lt-tb'><i style='width:{100 * x.v:.0f}%'></i>"
                   f"<u style='left:{100 * x.p:.0f}%'></u></span><b>{100 * x.v:.0f} %</b>"
                   f"<small>esperado {100 * x.p:.0f} % · {int(x.n)}</small></div>" for k, x in t.iterrows())
    last = D[D.matchday == D.matchday.max()]
    lis = ""
    import urllib.parse
    con_ficha = set(db.query("SELECT DISTINCT match_id FROM catalog WHERE kind='live'").match_id)
    for mid, g in last.groupby("match_id"):
        r = m[m.match_id == mid].iloc[0]
        okp, n = int(g.ok.sum()), len(g)
        hr = f"#{slug(mid)}-final" if mid in con_ficha else f"#a/{urllib.parse.quote(mid)}"
        lis += (f"<a class='lt-m' href='{hr}'><span>{e(r.home)} {int(r.fthg)}-{int(r.ftag)} {e(r.away)}</span>"
                f"<span class='lt-mb'><i style='width:{100 * okp / n:.0f}%'></i></span><b>{okp}/{n}</b></a>")
    return f"""<p class="lead2">Aquí no se mide si acertamos el resultado, sino si leímos bien <b>cómo se iba a jugar</b>: posesión,
tiros de cada equipo, quién iba a tirar más y los cruces que señalamos antes de cada partido. Cada punto tiene su probabilidad de
cumplirse según nuestros propios números (un margen pensado para 6 de cada 10 veces, que en recuentos bajos cubre algo más), así que la
nota se compara con lo esperado: si cumplimos más de lo que esperábamos, leemos mejor de lo que creemos; si menos, nos equivocamos más
de lo que reconocen nuestros márgenes.</p>
<div class="np-box big4">{tiles}</div>
<div class="dgrid"><div class="dcol"><div class="panel"><h3>Jornada a jornada</h3><div class="lt-bars">{bars}</div>
<p class="note">La raya de cada barra es lo que esperábamos esa jornada.</p></div></div>
<div class="dcol"><div class="panel"><h3>Qué leemos mejor y peor</h3>{rows}<p class="note">La raya es lo esperado; el número pequeño, cuántas veces se ha comprobado. Arriba, lo que leemos mejor de lo que esperábamos.</p></div></div></div>
<div class="panel"><h3>La última jornada, partido a partido</h3><div class="lt-ms">{lis}</div></div>"""


def lessons_html(r) -> str:
    from . import analyst
    tag = f"{r.home} - {r.away}"
    # las lecciones de método («[interno]»: cómo sellamos, cómo revisamos) se leen antes de cada previa pero no se publican
    ls = [l.split(": ", 1)[1] if ": " in l else l for l in analyst.lessons(200) if tag in l.split(": ", 1)[0] and "[interno]" not in l]
    if not ls:
        return ""
    return ("<div class='panel'><h3>Lo que hemos aprendido</h3><ul class='news'>"
            + "".join(f"<li>📓 {e(x)}</li>" for x in ls) + "</ul></div>")


def played_views(matches: pd.DataFrame, res: dict, days: int = 120) -> tuple[str, str]:
    """Partidos ya jugados (o en juego) de los últimos días con previa/pronóstico emitido antes del
    inicio: fila en la lista y ficha «qué dijimos y qué pasó»."""
    import json as _json
    from .recap import kickoff_utc, match_recap, pre_kickoff
    now = pd.Timestamp.now(tz="UTC")
    m = matches[(matches.date >= pd.Timestamp.today().normalize() - pd.Timedelta(days=days))].copy()
    m["ko"] = kickoff_utc(m).to_numpy()
    m = m[(m.ko <= now) | m.played]
    if m.empty:
        return "", ""
    cat = db.query("SELECT match_id, run_id, created_at FROM catalog WHERE kind='live' GROUP BY match_id, run_id")
    cat = pre_kickoff(cat, matches) if not cat.empty else cat
    m = m[m.match_id.isin(set(cat.match_id))]
    if m.empty:
        return "", ""
    det = {d["match_id"]: d for d in match_recap(list(m[m.played].match_id), matches)}
    au = res.get("autopsy")
    tb = db.load_table("team_box")
    rows, details = [], []
    ko_es = dict(zip(m.match_id, pd.to_datetime(m.ko, utc=True).dt.tz_convert("Europe/Madrid")))
    last_jd = None
    for r in m.sort_values(["matchday", "ko"], ascending=[False, False]).itertuples():
        sid = slug(r.match_id) + "-final"
        jd = f"Jornada {int(r.matchday)}"
        if jd != last_jd:
            rows.append(f"<h3 class='day'>{e(jd)}</h3>")
            last_jd = jd
        doc = res.get("analyst", {}).get(r.match_id)
        aum = au[au.match_id == r.match_id] if au is not None and not au.empty else None
        hits = (aum.estado == "acierto").sum() if aum is not None and len(aum) else None
        tot = aum.estado.isin(["acierto", "fallo"]).sum() if aum is not None and len(aum) else None
        status = f"{int(r.fthg)}-{int(r.ftag)}" if r.played else "En juego / sin resultado aún"
        chip = (f"<span class='chip ok'>Tesis {hits}/{tot}</span>" if tot else "")
        rows.append(f"""<a class="mrow done" href="#{sid}"><span class="mt">{ko_es[r.match_id]:%H:%M}<small>{fdate(r.date)}</small></span>
  <span class="mteams"><b>{e(r.home)}</b><b>{e(r.away)}</b></span>
  <span class="mscore">{e(status)}</span>
  <span class="mpick"><span class="rk">Qué dijimos y qué pasó</span><span class="mchips">{chip}</span></span>
  <span class="mgo" aria-hidden="true">›</span></a>""")
        d = det.get(r.match_id)
        jd_r = JD.setdefault(int(r.matchday), {"up": [], "done": [], "prev": []})
        # en juego y todavía en la lista de pendientes: una sola fila en la jornada, la de la previa
        if r.played or not any(x["info"]["mid"] == r.match_id for x in jd_r["up"]):
          jd_r["done"].append(
            {"ko": ko_es[r.match_id], "html": fx_row(sid, f"{ko_es[r.match_id]:%H:%M}", r.home, r.away,
                                                   tuple(d["pred_1x2"]) if d else None, r.date,
                                                   score=(int(r.fthg), int(r.ftag)) if r.played else None,
                                                   ko=ko_es[r.match_id]),
             "info": {"home": r.home, "away": r.away, "p": tuple(d["pred_1x2"]) if d else None, "mid": r.match_id, "sid": sid,
                      "ko": ko_es[r.match_id], "score": (int(r.fthg), int(r.ftag)) if r.played else None}})
        body = []
        rec_card = recomendacion_jugada_html(r.match_id, r.home, r.away, matches) if r.played else ""
        if d:
            p1 = d["pred_1x2"]
            # 12/12/2026: sin «a lo que pasó le dábamos» (repetía una de las tres cifras) y sin el «–» que salía
            # cuando faltaba la probabilidad del marcador final
            _mm, _pm = d.get("marcador_mas_probable"), d.get("prob_marcador_real")
            _fin = f"{int(r.fthg)}-{int(r.ftag)}" if r.played else ""
            _pmt = nombres.sin_cero(pct(_pm, 1).replace(".", ",")) if _pm is not None and _pm == _pm else ""
            _marc = ("" if not _mm else f" El {_fin} final era el marcador que más esperábamos ({_pmt})." if _fin == _mm and _pmt
                     else f" El marcador más probable era el {e(_mm)}" + (f"; al {_fin} final le dábamos un {_pmt}." if _fin and _pmt else "."))
            _q3 = pct3(p1)   # el mismo redondeo que las cajas de la cabecera (suman 100)
            # 20/12/2026: el 1 X 2 ya está en las casillas de la cabecera («Nuestro pronóstico»); aquí solo el marcador más esperado
            body.append((f"<p class='an-p'>{_marc.strip()}</p>" if _marc.strip() else "")
                        + f"<!--INT--><p class='an-p'>De las <b>{d['seguros_total']}</b> opciones que veíamos probables (entre el 60 y el 95 %), se cumplieron "
                        f"<b>{d['seguros_cumplidos']}</b>; esperábamos unas {round(d['seguros_esperado'])}.</p><!--/INT-->")
            li_ = lambda l: (f"<li><span class='{ {'win': 'res-win', 'lose': 'res-lose'}.get(l['resultado'], 'nd') }'>"
                             f"{ {'win': '✓', 'lose': '✗', 'void': '↺'}.get(l['resultado'], '·') }</span> {e(team_named(_sel_vis(l['seleccion']), r.home, r.away))} "
                             f"<span class='nd'>({e(recap.REC_NOMBRE.get(l['tipo'], _tipo(l['tipo'])).lower() if l.get('recomendada') else _tipo(l['tipo']))})</span></li>")
            # las combinadas que no eran la recomendación se siguen en Interno, no en la ficha
            otras = [l for l in d["recomendaciones"] if not l.get("recomendada")
                     and not str(l["tipo"]).startswith(("partido", "combinada"))]
            if otras:
                body.append(f"<!--INT--><details class='ap-more'><summary>Otras estimaciones del partido ({len(otras)})</summary>"
                            f"<ul class='news'>{''.join(li_(l) for l in otras)}</ul></details><!--/INT-->")
        # estadística real frente a lo esperado
        if r.played:
            # 20/12/2026: lo que se guardó antes del partido, igual que en las no jugadas (el blend manda si lo hay); y los goles
            # esperados, si la fila EXP no los trae, de la probabilidad de 0 goles del catálogo (lo que enseña la cabecera)
            pe = db.query("SELECT model, market, outcome, value, run_id, created_at FROM predictions WHERE kind='live' AND match_id=? AND model IN ('ml','blend') AND market='EXP'", (r.match_id,))
            pe = pre_kickoff(pe.assign(match_id=r.match_id), matches) if not pe.empty else pe
            E = {}
            for _mdl in ("ml", "blend"):
                _pm = pe[pe.model == _mdl] if not pe.empty else pe
                if not _pm.empty:
                    _pm = _pm[_pm.run_id == _pm.run_id.max()]
                    E.update(dict(zip(_pm.outcome, _pm.value)))
            if E.get("home_goals") is None or E.get("away_goals") is None:
                try:
                    _cg = db.query("SELECT market, outcome, prob_raw, run_id, created_at FROM catalog WHERE kind='live' AND match_id=? AND market IN ('L_TOT0.5','V_TOT0.5') AND outcome='menos'", (r.match_id,))
                    _cg = pre_kickoff(_cg.assign(match_id=r.match_id), matches) if not _cg.empty else _cg
                    if not _cg.empty:
                        _cg = _cg[_cg.run_id == _cg.run_id.max()]
                        _rw = dict(zip(_cg.market, _cg.prob_raw))
                        E["home_goals"] = float(-np.log(max(_rw["L_TOT0.5"], 1e-9)))
                        E["away_goals"] = float(-np.log(max(_rw["V_TOT0.5"], 1e-9)))
                except Exception:
                    pass
            t = tb[tb.match_id == r.match_id].set_index("side") if tb is not None else None
            _pos_r = ((float(t.loc["home", "possessionPct"]), float(t.loc["away", "possessionPct"]))
                      if t is not None and "home" in t.index and "away" in t.index else None)
            body.insert(1 if d else 0, previsto_real_html(r, E, _pos_r))
            jp = db.query("SELECT player_id, jugador, market, prob, result, created_at, match_id FROM player_preds WHERE kind='live' AND match_id=? AND result IS NOT NULL", (r.match_id,))
            if not jp.empty:
                jp = pre_kickoff(jp, matches).sort_values("created_at")
                jp = jp.assign(_q=jp.player_id.fillna(jp.jugador)).drop_duplicates(["_q", "market"], keep="last")
                from .player_markets import SHORT as lab
                top = jp[jp.result != "void"].sort_values("prob", ascending=False).groupby("market").head(3)
                li = "".join(f"<li><span class='{ 'res-win' if x.result == 'win' else 'res-lose' }'>{'✓' if x.result == 'win' else '✗'}</span> "
                             f"{lab[x.market]}: {jl(x.jugador)} <span class='nd'>({pct(x.prob)})</span></li>" for x in top.itertuples())
                body.append(f"<!--INT--><h4 class='an-h'>Jugadores (los 3 más probables de cada mercado)</h4><ul class='news'>{li}</ul><!--/INT-->")
        sc_ = (int(r.fthg), int(r.ftag)) if r.played else None
        _rk = ko_es.get(r.match_id, r.date)
        _real = (0 if sc_[0] > sc_[1] else (1 if sc_[0] == sc_[1] else 2)) if sc_ else None
        _head = ficha_header(r, _day_label(pd.Timestamp(r.date)) + (f", {pd.Timestamp(_rk):%H:%M}" if sc_ else ""), score=sc_,
                             estado="" if sc_ else "Sin resultado aún", p=tuple(d["pred_1x2"]) if d else None, real=_real,
                             note="Nuestro pronóstico")
        _X = played_xi(r.match_id) if sc_ else ({}, {}, {})
        _pc = ""
        if sc_:     # 21/12/2026: «El partido» (campo, cifras y reloj); si no hay once, queda la línea, las cifras y los onces de antes
            try:
                _pc = _pcm.bloque_partido(_sys.modules[__name__], r)
            except Exception as ex:
                print(f"[aviso] el partido en el campo de {r.match_id}: {ex}")
        _lu = "" if _pc else lineup_card(r.home, r.away, _X[0], _X[1], _X[2], "Once inicial", slug(r.match_id)[2:] + "f", r.match_id if sc_ else None)
        # 21/12/2026 (P20, aprobado): «Lo que no esperábamos» (antes en el Resumen) y «Previsto y real» (antes la pestaña Pronósticos)
        # van al final de Crónica y análisis
        _sp_ = surprises_html(r.match_id, d, r.home, r.away, sc_) if sc_ else ""
        _sorp_pn = f"<div class='panel sp-pn'><h3>Lo que no esperábamos</h3>{_sp_}</div>" if _sp_ else ""
        _bj_ = "".join(body)
        _prev_pn = (f"<div class='panel cmp cr-p pr-p' style='{cc_style(r.home, r.away)}'><h3>Previsto y real</h3>{_bj_}</div>"
                    if re.sub(r"<!--INT-->.*?<!--/INT-->", "", _bj_, flags=re.S).strip() else "")
        _colj = ""
        if sc_:      # la columna de la crónica (13/12/2026)
            try:
                _tbm = tb[tb.match_id == r.match_id].set_index("side") if tb is not None else None
                _pos = ((float(_tbm.loc["home", "possessionPct"]), float(_tbm.loc["away", "possessionPct"]))
                        if _tbm is not None and {"home", "away"} <= set(_tbm.index) else None)
                _colj = _fx.columna_jugado_html(r, {"goles": _goles_cabecera(r.match_id, r.home, r.away, sc_), "E": E,
                                                    "inc": incidencias(r.match_id),
                                                    "p": tuple(d["pred_1x2"]) if d else None, "poss": _pos,
                                                    "mm": d.get("marcador_mas_probable") if d else None})
            except Exception as ex:
                print(f"[aviso] columna de la crónica ({r.home}-{r.away}): {ex}")
        details.append(named_html(f"""<section class="detail" id="{sid}" style="{cc_style(r.home, r.away)}" hidden>
  <a class="back" href="#inicio">← Todos los partidos</a>
  {_head}
  <nav class="fnav" role="tablist" aria-label="Secciones del partido">
    <button type="button" data-ft="resumen" aria-selected="true">Resumen</button>
    <button type="button" data-ft="cronica" aria-selected="false">Crónica y análisis</button>
    {'<!--INT--><button type="button" data-ft="todo" aria-selected="false">Partido completo</button><!--/INT-->' if r.played else ''}
    <button type="button" data-ft="clasif" aria-selected="false">Clasificación</button>
  </nav>
  <div class="ftab" data-ft="resumen">
    {resumen_jugado_html(r, d, sc_, _lu, rec_card, _pc)}
  </div>
  <div class="ftab" data-ft="cronica" hidden>
    {'<div class="lc-wrap" data-sec=".lc-main > .panel, .lc-main > .dgrid > .dcol > .panel, .lc-main > details.panel"><div class="lc-main">' if _colj else ''}
    {cronica_html(r) or ('<p class="cr-pend">La crónica de este partido aún no está escrita.</p>' if r.played else '')}
    {(lambda LX, pv, ls: LX["ev"] + _previa_jugada_html(pv, LX, (r.home, r.away)) + ls)(
        lectura_html(r.match_id, played=bool(r.played), partes=True, tiros=((E.get('hs'), E.get('as')) if r.played else None)),
        analyst_html(doc, aum, (r.home, r.away), sin_tesis=_cronica_con_listas(r), partes=True), lessons_html(r))}
    {_sorp_pn}{_prev_pn}
    {('</div>' + _colj + '</div>') if _colj else ''}
  </div>
  {f'<!--INT--><div class="ftab" data-ft="todo" hidden><div class="arch-embed" data-mid="{e(r.match_id)}"></div></div><!--/INT-->' if r.played else ''}
  <div class="ftab" data-ft="clasif" hidden>{clasif_tab(r.home, r.away)}</div>
  <a class="back" href="#inicio">← Todos los partidos</a>
</section>""", r.home, r.away))
    return "\n".join(rows), "\n".join(details)


def combos_html(res) -> str:
    info = res["target"].set_index("match_id")
    gid = "multi-gen" if (res.get("ladder") or {}).get("multi") else None
    key = lambda l: f"{info.loc[l['match_id']].home} - {info.loc[l['match_id']].away}: {_sel_label(l['market'], l['outcome'])}"
    out = []
    for i, cb in enumerate(res["combos"], 1):
        legs = "".join(
            f"<div class='leg'><span>{e(_leg_vis(l, info.loc[l['match_id']].home, info.loc[l['match_id']].away))}"
            f"<small>{e(info.loc[l['match_id']].home)} – {e(info.loc[l['match_id']].away)}</small></span>"
            f"<span class='num'>{nivel_p(l['prob'])}{_leg_x(key(l)) if gid else ''}</span></div>" for l in cb["legs"])
        tr = cb.get("tramo", ("", ""))
        out.append(f"""<div class="combo"{f' data-lad="{gid}" data-lo="{tr[0]}" data-hi="{tr[1]}" data-name="{e(cb.get("perfil", ""))}"' if gid else ''}><div class="cb-body"><div class="combo-head"><span class="eyebrow">{e(cb.get('perfil', f'Opción {i}'))} · {len(cb['legs'])} selecciones</span></div>
  <div class="combo-head"><span class="big">{nivel_p(cb['prob'])}</span></div>
  
  {legs}{_mine(cb['prob'], False, "varios", " + ".join(key(l) for l in cb['legs']), "multi", STAKE_W.get(cb.get('perfil', ''), 0.5), cb['odds'])}</div>{_cb_ctl(gid)}</div>""")
    return "".join(out) or "<p class='note'>No hay combinación de selecciones seguras en el rango de cuota.</p>"


def values_html(res) -> str:
    v = res["values"]
    if v.empty:
        return "<p class='note'>Ahora mismo el modelo no ve ventaja suficiente sobre las cuotas en ese rango.</p>"
    info = res["target"].set_index("match_id")
    rows = ["<div class='tbl-wrap'><table><thead><tr><th class='l'>Partido</th><th class='l'>Apuesta</th><th>Cuota</th>"
            "</tr></thead><tbody>"]
    for r in v.sort_values("ev", ascending=False).itertuples():
        t = info.loc[r.match_id]
        rows.append(f"<tr><td class='l'>{e(t.home)} – {e(t.away)}</td><td class='l'>{e(_lab_v(r, t))}</td><td>{_c(r.odds)}</td></tr>")
    rows.append("</tbody></table></div>")
    return "".join(rows)


def track_record_html(summary: pd.DataFrame, title_note: str) -> str:
    if summary.empty:
        return "<p class='note'>Sin datos todavía.</p>"
    names = {"seguro": "Mercados seguros", "combinada": "Combinadas", "valor": "Simples con valor"}
    rows = ["<div class='tbl-wrap'><table><thead><tr><th class='l'>Tipo</th><th>Apuestas</th><th>Acierto esperado</th>"
            "<th>Acierto real</th><th>Cuota media</th><th>Beneficio (u)</th><th>Rentabilidad</th></tr></thead><tbody>"]
    for r in summary.itertuples():
        cls = "res-win" if r.roi > 0 else "res-lose"
        rows.append(f"<tr><td class='l'>{names.get(r.tipo, r.tipo)}</td><td>{int(r.apuestas)}</td><td>{pct(r.esperado, 1)}</td>"
                    f"<td>{pct(r.acierto, 1)}</td><td>{r.cuota_media:.2f}</td><td class='{cls}'>{_sg(r.beneficio)}</td>"
                    f"<td class='{cls}'>{_sg(r.roi * 100, 1, '%')}</td></tr>")
    rows.append(f"</tbody></table></div><p class='note'>{title_note}</p>")
    return "".join(rows)


TIPOS = {"recomendada": "la recomendada", "seguro": "segura", "partido1": "combinada muy conservadora", "partido2": "combinada conservadora",
         "partido3": "combinada equilibrada", "partido4": "combinada ambiciosa", "combinada": "combinada de varios partidos",
         "valor": "simple con valor"}


def _tipo(t) -> str:
    return TIPOS.get(str(t), str(t))


def recap_html(det: list[dict]) -> str:
    if not det:
        return "<p class='note'>Todavía no hay partidos con pronóstico publicado y resultado.</p>"
    out = []
    for d in det:
        legs = "".join(
            f"<div class='leg'><span><span class='res-{l['resultado'] or 'void'}'>"
            f"{ {'win': '✓', 'lose': '✗', 'void': '↺'}.get(l['resultado'], '·') }</span> {e(team_named(_sel_vis(l['seleccion']), d['local'], d['visitante']))}"
            f"<small>{e(recap.REC_NOMBRE.get(l['tipo'], _tipo(l['tipo'])).lower())}</small></span><span class='num'>{nivel_p(l['prob'])}</span></div>"
            for l in d["recomendaciones"] if l.get("recomendada"))
        n_o = sum(1 for l in d["recomendaciones"] if not l.get("recomendada"))
        legs += f"<p class='note'>Y {n_o} estimaciones más, que no eran la recomendación.</p>" if n_o else ""
        out.append(f"""<div class="combo"><div class="combo-head"><span class="eyebrow">{e(d['fecha'])}</span>
<span class="sub">a ese resultado le dábamos un {pct(d['prob_resultado'])}</span></div>
<div class="combo-head"><span class="rc-t">{e(d['local'])} <b>{e(d['marcador'])}</b> {e(d['visitante'])}</span></div>
<p class="note">Opciones probables cumplidas: {d['seguros_cumplidos']} de {d['seguros_total']} (esperábamos unas {round(d['seguros_esperado'])}).
{('Sorpresas: ' + e('; '.join(_sel_vis(x) for x in d['sorpresas']))) if d['sorpresas'] else ''}</p>{legs}</div>""")
    return "<div class='two'>" + "".join(out) + "</div>"


def group_table(g: pd.DataFrame) -> str:
    if g.empty:
        return ""
    rows = ["<div class='tbl-wrap'><table><thead><tr><th class='l'>Grupo de mercados</th><th>Selecciones evaluadas</th>"
            "<th>Prob. media predicha</th><th>Frecuencia real</th><th>Brier</th></tr></thead><tbody>"]
    for r in g.sort_values("selecciones", ascending=False).itertuples():
        rows.append(f"<tr><td class='l'>{e(r.grupo)}</td><td>{num(r.selecciones)}</td><td>{pct(r.prob_media, 1)}</td>"
                    f"<td>{pct(r.real, 1)}</td><td>{r.brier:.4f}</td></tr>")
    rows.append("</tbody></table></div>")
    return "".join(rows)


def drift_table(dm: pd.DataFrame) -> str:
    if dm.empty:
        return ""
    rows = ["<div class='tbl-wrap'><table><thead><tr><th class='l'>Selección</th><th>Casos</th><th>Predicho</th>"
            "<th>Real</th><th>Desvío</th></tr></thead><tbody>"]
    for r in dm.itertuples():
        rows.append(f"<tr><td class='l'>{e(r.seleccion)}</td><td>{num(r.n)}</td><td>{pct(r.pred, 1)}</td>"
                    f"<td>{pct(r.real, 1)}</td><td>{_sg(100 * r.desvio, 1, ' pp')}</td></tr>")
    rows.append("</tbody></table></div>")
    return "".join(rows)


def perf_table(sc: pd.DataFrame) -> str:
    if sc.empty:
        return "<p>Aún no hay predicciones evaluadas. Ejecuta <code>python -m futbol backtest</code>.</p>"
    out = ["<div class='tbl-wrap'><table><thead><tr><th class='l'>Mercado</th><th class='l'>Modelo</th>"
           "<th>Partidos</th><th>Log-loss</th><th>Brier</th><th>RPS</th><th>Acierto favorito</th></tr></thead><tbody>"]
    for market in [m for m in MARKET_NAMES if m in set(sc.market)]:
        g = sc[sc.market == market].sort_values("log_loss")
        best = g.log_loss.min()
        for i, r in enumerate(g.itertuples()):
            cls = " class='best'" if r.log_loss == best else ""
            rps = f"{r.rps:.4f}" if hasattr(r, "rps") and r.rps == r.rps else "–"
            out.append(f"<tr><td class='l'>{e(MARKET_NAMES[market]) if i == 0 else ''}</td>"
                       f"<td class='l'>{e(MODEL_NAMES.get(r.model, r.model))}</td><td>{r.n}</td>"
                       f"<td{cls}>{r.log_loss:.4f}</td><td>{r.brier:.4f}</td><td>{rps}</td><td>{pct(r.acierto, 1)}</td></tr>")
    out.append("</tbody></table></div>")
    return "".join(out)


def calibration_svg(cal: pd.DataFrame) -> str:
    W, H, P = 360, 300, 40
    sx = lambda v: P + v * (W - P - 12)
    sy = lambda v: H - P - v * (H - P - 12)
    parts = [f"<svg viewBox='0 0 {W} {H}' width='100%' role='img' aria-label='Gráfico de calibración'>"]
    for t in (0, .25, .5, .75, 1):
        parts.append(f"<line x1='{sx(0)}' x2='{sx(1)}' y1='{sy(t)}' y2='{sy(t)}' stroke='var(--line)' fill='none'/>")
        parts.append(f"<text x='{P - 6}' y='{sy(t) + 4}' text-anchor='end'>{int(t * 100)}%</text>")
        parts.append(f"<text x='{sx(t)}' y='{H - P + 16}' text-anchor='middle'>{int(t * 100)}%</text>")
    parts.append(f"<line x1='{sx(0)}' y1='{sy(0)}' x2='{sx(1)}' y2='{sy(1)}' stroke='var(--draw)' stroke-dasharray='4 4' fill='none'/>")
    c = cal[cal.n >= 15]
    pts = " ".join(f"{sx(r.pred):.1f},{sy(r.real):.1f}" for r in c.itertuples())
    parts.append(f"<polyline points='{pts}' fill='none' stroke='var(--accent)' stroke-width='2'/>")
    nmax = c.n.max() if len(c) else 1
    for r in c.itertuples():
        rad = 3 + 5 * np.sqrt(r.n / nmax)
        parts.append(f"<circle cx='{sx(r.pred):.1f}' cy='{sy(r.real):.1f}' r='{rad:.1f}' fill='var(--accent)'>"
                     f"<title>Predicho {pct(r.pred, 1)} · ocurrió {pct(r.real, 1)} · {r.n} casos</title></circle>")
    parts.append(f"<text x='{sx(.5)}' y='{H - 4}' text-anchor='middle'>probabilidad predicha</text>")
    parts.append(f"<text x='12' y='{sy(.5)}' text-anchor='middle' transform='rotate(-90 12 {sy(.5)})'>frecuencia real</text>")
    parts.append("</svg>")
    return "".join(parts)


def season_svg(bt: pd.DataFrame, matches: pd.DataFrame) -> str:
    """Log-loss 1X2 por temporada: modelo final vs mercado."""
    real = evaluate.realized(matches)
    p = bt[(bt.market == "1X2")].merge(real, on=["match_id", "market"])
    p = p[p.outcome == p.actual].merge(matches[["match_id", "season"]], on="match_id")
    p["ll"] = -np.log(np.clip(p.value, 1e-12, 1))
    t = p.groupby(["season", "model"]).ll.mean().unstack()
    if t.empty or "blend" not in t:
        return ""
    seasons = list(t.index)
    series, cols = {}, {}
    for model, nombre, color in (("blend", "Nuestro modelo", "#2563b8"), ("mercado", "Casas de apuestas", "#6b7783")):
        if model in t:
            series[nombre] = [(i, float(v)) for i, v in enumerate(t[model]) if v == v]
            cols[nombre] = color
    labels = [f"{x[2:4]}/{x[5:]}" for x in seasons]
    return line_svg(series, labels, "", 240, cols, zero=False, fmt=lambda v: f"{v:.3f}".replace(".", ","), tips=seasons)


def weights_block(weights: dict) -> str:
    rows = []
    for m, (w, n) in weights.items():
        rows.append(f"<div class='wrow'><span>{e(MARKET_NAMES.get(m, m))}</span>"
                    f"<div class='meter' title='Peso Dixon-Coles {pct(w)}'><i style='width:{100 * w:.0f}%'></i></div>"
                    f"<span>{pct(w)} / {pct(1 - w)}</span></div>")
    return "".join(rows)


def sim_table(sim: pd.DataFrame) -> str:
    out = ["<div class='tbl-wrap'><table><thead><tr><th class='l'>Equipo</th><th>Pts</th><th>Pts esperados</th>"
           "<th>Campeón</th><th>Top 4</th><th>Top 6</th><th>Descenso</th></tr></thead><tbody>"]
    for r in sim.itertuples():
        def cell(v):
            return f"<td class='cellbar'><i style='width:{100 * v:.0f}%'></i><span class='prob'>{pct(v, 1) if v >= .001 else '–'}</span></td>"
        out.append(f"<tr><td class='l'>{e(r.equipo)}</td><td>{r.puntos_actuales}</td><td>{r.puntos_esperados:.1f}</td>"
                   f"{cell(r.campeon)}{cell(r.top4)}{cell(r.top6)}{cell(r.descenso)}</tr>")
    out.append("</tbody></table></div>")
    return "".join(out)


def misses_table(mi: pd.DataFrame) -> str:
    lab = {"H": "Local", "D": "Empate", "A": "Visitante"}
    out = ["<div class='tbl-wrap'><table><thead><tr><th class='l'>Fecha</th><th class='l'>Partido</th><th>Resultado</th>"
           "<th class='l'>Ocurrió</th><th>Probabilidad que le dimos</th></tr></thead><tbody>"]
    for r in mi.itertuples():
        out.append(f"<tr><td class='l'>{r.date:%d/%m/%Y}</td><td class='l'>{e(r.home)} – {e(r.away)}</td>"
                   f"<td>{int(r.fthg)}-{int(r.ftag)}</td><td class='l'>{lab[r.actual]}</td><td>{pct(r.value, 1)}</td></tr>")
    out.append("</tbody></table></div>")
    return "".join(out)


RELDATE_JS = r"""<script>
(function () {   // «Hoy» y «Mañana» se calculan al abrir la página, no al generarla
  let d0 = new Date(); const iso = x => x.getFullYear() + "-" + String(x.getMonth() + 1).padStart(2, "0") + "-" + String(x.getDate()).padStart(2, "0");
  let today, tom; const hoy = () => { d0 = new Date(); today = iso(d0); tom = iso(new Date(d0.getFullYear(), d0.getMonth(), d0.getDate() + 1)); }; hoy();
  const dias = root => root.querySelectorAll("[data-day]").forEach(el => {
    const lab = el.dataset.day === today ? "Hoy" : (el.dataset.day === tom ? "Mañana" : "");
    if ((el._lab || "") === lab) return; el._lab = lab;   // solo se toca lo que cambia
    const rel = el.querySelector(".rel"), dl = el.querySelector(".dl");
    if (rel) { rel.textContent = lab; rel.hidden = !lab; }
    if (dl) { if (dl._o == null) dl._o = dl.innerHTML; if (lab) dl.textContent = lab; else dl.innerHTML = dl._o; }   // pasada la medianoche vuelve la fecha
    el.classList.toggle("today", lab === "Hoy");
  });
  dias(document);
  const vivos = root => { const now = Date.now();   // partido empezado y todavía sin resultado en el panel
    root.querySelectorAll(".pp-auto[data-ko]").forEach(x => { const t = Date.parse(x.dataset.ko); if (!isNaN(t) && now > t - 50 * 60000) x.hidden = true; });
    root.querySelectorAll("a.fx[data-ko], a.mc[data-ko]").forEach(a => {   // la lista de la jornada y, en la Portada, «Próximos partidos»
      const t = Date.parse(a.dataset.ko), em = a.querySelector(".live");
      if (!em || isNaN(t) || now < t) return;
      const s = now < t + 135 * 60000 ? "En juego" : "Terminado"; if (!em.hidden && em.textContent === s) return;
      em.textContent = s; em.hidden = false; a.classList.toggle("fin", s === "Terminado");
    });
  };
  vivos(document);
  // la cuenta atrás de la cabecera del partido: «Empieza en 2 días y 5 h», «en 40 min», «En juego»; luego se esconde
  const cuenta = (root = document) => root.querySelectorAll(".fh-cd[data-ko]").forEach(x => {
    const t = Date.parse(x.dataset.ko), d = t - Date.now(); let s = "";
    if (!isNaN(t) && d > 0) {
      const m = Math.max(1, Math.round(d / 60000)), h = Math.floor(m / 60), dd = Math.floor(h / 24);
      // con espacios duros: en el móvil no queda «13 H» ni «MIN» solo en una línea (10/12/2026)
      s = "Empieza en " + (dd >= 1 ? dd + (dd > 1 ? "\u00a0días" : "\u00a0día") + (h % 24 ? " y\u00a0" + (h % 24) + "\u00a0h" : "")
                         : h >= 1 ? h + "\u00a0h" + (m % 60 ? " y\u00a0" + (m % 60) + "\u00a0min" : "") : m + "\u00a0min");
    } else if (!isNaN(t) && d > -135 * 60000) s = "En juego";
    if (x.textContent !== s) x.textContent = s; x.hidden = !s;
  });
  // la hora del partido en la zona de quien lo mira, con la de España al lado (c4): solo si no coinciden
  const tz = (root = document) => root.querySelectorAll(".fh-tz[data-ko]").forEach(x => {
    const t = new Date(x.dataset.ko); if (isNaN(t)) return;
    try {
      const f = z => new Intl.DateTimeFormat("es-ES", { timeZone: z, weekday: "short", hour: "2-digit", minute: "2-digit" }).formatToParts(t)
        .reduce((o, p) => (o[p.type] = p.value, o), {});
      const aqui = Intl.DateTimeFormat().resolvedOptions().timeZone, a = f(aqui), es = f("Europe/Madrid");
      if (a.hour === es.hour && a.minute === es.minute) return;
      const dia = a.weekday !== es.weekday ? a.weekday.replace(".", "") + " " : "";
      x.innerHTML = "<span class='tz-p'>Tu hora <b>" + dia + a.hour + ":" + a.minute + "</b></span><span class='tz-s'> · </span><span class='tz-p'>En España " + es.hour + ":" + es.minute + "</span>";   // cada hora entera (21/12/2026)
      x.hidden = false;
    } catch (e) {}
  });
  cuenta(); tz(); setInterval(() => { cuenta(); hoy(); dias(document); vivos(document); }, 30000);   // con la página abierta, «En juego» y «Hoy» también se ponen al día (25/12/2026)
  (window.__secIni = window.__secIni || []).push(root => { dias(root); vivos(root); cuenta(root); tz(root); });   // fichas y jornadas que se montan al abrirlas
  const D = ["Domingo", "Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"], M = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
  document.querySelectorAll("[data-today]").forEach(el => { el.textContent = D[d0.getDay()] + " " + d0.getDate() + " de " + M[d0.getMonth()]; });
})();
</script>"""

# los ficheros que se piden al abrir una ficha: si la conexión falla se prueba tres veces, y el que los pide no guarda el
# fallo (antes, un corte de un segundo dejaba todas las fichas de jugador sin cargar hasta recargar la página; 25/12/2026)
DATOS_JS = """<script>
window.LabDatos = async u => {
  for (let i = 0; ; i++) {
    try { const r = await fetch(u); if (!r.ok) throw new Error(r.status); return await r.json(); }
    catch (e) { if (i > 1) throw e; await new Promise(s => setTimeout(s, i ? 1500 : 500)); }
  }
};
</script>"""

JORNADAS_JS = r"""
<script>
(() => {
  const sel = document.getElementById("asel");   // con una sola jornada no hay selector (B8, 20/12/2026), pero los partidos se siguen eligiendo
  if (!sel && !document.querySelector(".apk")) return;
  const cif = document.querySelector(".vst-ap .vst-n > div");   // la cifra de la cabecera dice lo de la jornada elegida
  const show = v => {
    document.querySelectorAll(".ad").forEach(b => { b.hidden = b.dataset.ad !== v; }); sel.value = v;
    const d = document.querySelector('.ad[data-ad="' + v + '"]');
    if (cif && d && d.dataset.cif) { cif.firstElementChild.textContent = d.dataset.n; cif.lastElementChild.textContent = d.dataset.cif; }
  };
  if (sel) {
    sel.addEventListener("change", () => show(sel.value));
    document.querySelectorAll("[data-ad-d]").forEach(b => b.addEventListener("click", () => {
      const i = sel.selectedIndex + Number(b.dataset.adD); if (i >= 0 && i < sel.options.length) show(sel.options[i].value); }));
  }
  document.addEventListener("click", ev => {   // elegir partido dentro de la jornada
    const b = ev.target.closest(".apk"); if (!b) return;
    const box = b.closest(".ad");
    box.querySelectorAll(".apk").forEach(x => x.setAttribute("aria-pressed", x === b ? "true" : "false"));
    box.querySelectorAll(".apm").forEach(x => { x.hidden = x.dataset.m !== b.dataset.m; x.classList.remove("entra"); });
    const p = box.querySelector(".apm:not([hidden])");
    if (!p) return;
    void p.offsetWidth; p.classList.add("entra");     // el billete entra despacio, sin saltos bruscos
    if (p.getBoundingClientRect().top > innerHeight * 0.6 && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
      const abh = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--ab-h")) || 0;
      const y0 = scrollY, y1 = scrollY + p.getBoundingClientRect().top - abh - 16, t0 = performance.now(), dur = 900;
      const ease = t => t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
      const paso = now => { const t = Math.min(1, (now - t0) / dur); scrollTo(0, y0 + (y1 - y0) * ease(t)); if (t < 1) requestAnimationFrame(paso); };
      requestAnimationFrame(paso);
    }
  });
})();
</script>
<script>
document.addEventListener("click", ev => {
  const b = ev.target.closest(".seg-tabs button"); if (!b) return;
  const box = b.closest(".seg"); if (!box) return;
  box.querySelectorAll(".seg-tabs button").forEach(x => x.setAttribute("aria-pressed", x === b ? "true" : "false"));
  box.querySelectorAll(".seg-p").forEach(x => { x.hidden = x.dataset.k !== b.dataset.k; });
});
document.addEventListener("click", ev => {   // «Todas las estadísticas» del Pichichi y las Asistencias: abre Jugadores ya ordenado por esa cifra (B23, 20/12/2026)
  const a = ev.target.closest("a[data-st-q]"); if (!a) return;
  setTimeout(() => { const sec = document.getElementById("est-jugadores"); if (!sec) return;
    const b = [...sec.querySelectorAll(".st-q button")].find(x => x.textContent.trim() === a.dataset.stQ);
    const sel = sec.querySelector(".st-team"); if (sel && sel.value) { sel.value = ""; sel.dispatchEvent(new Event("change", {bubbles: true})); }
    if (b) b.click(); sec.scrollIntoView({block: "start"}); }, 150);
});
document.addEventListener("click", ev => {   // «Leer la crónica» desde la tira del Partido de la jornada: abre la ficha y su pestaña (B1, 20/12/2026)
  const a = ev.target.closest("a[data-ft-go]"); if (!a) return;
  const id = (a.getAttribute("href") || "").slice(1), k = a.dataset.ftGo; let n = 0;
  const t = setInterval(() => { const d = document.getElementById(id), b = d && d.querySelector('.fnav button[data-ft="' + k + '"]');
    if (b && !d.hidden) { clearInterval(t); b.click(); } else if (!(window.LabSec && window.LabSec.pendiente(id)) && ++n > 20) clearInterval(t); }, 40);
});
document.addEventListener("click", ev => {
  const go = ev.target.closest(".go-tab"); if (!go) return;
  const d = go.closest(".detail"); const t = d && d.querySelector('.fnav button[data-ft="' + go.dataset.go + '"]');
  if (t) {
    t.click();
    // con data-sec (orden nuevo de la ficha, 20/12/2026): baja arriba del todo de esa sección de la pestaña
    const sec = go.dataset.sec && d.querySelector('.ftab:not([hidden]) ' + go.dataset.sec);
    if (window.LabIx) window.LabIx.refresca();
    if (sec && window.LabIr) window.LabIr(sec, {resta: () => window.LabResta(d)});
    else window.LabFtTop(d, true);
  }
});
window.LabResta = d => { const f = d.querySelector(":scope > .fnav"), ix = d.querySelector(":scope > .ix-w"); return (f ? f.offsetHeight : 0) + (ix ? ix.offsetHeight : 0); };
// la barra de secciones se queda fija al bajar y enseña los dos escudos, los nombres y la hora o el marcador
window.LabFtTop = (d, force) => {
  const nav = d.querySelector(".fnav"), tab = d.querySelector(".ftab:not([hidden])"); if (!nav || !tab) return;
  if (!force && !nav.classList.contains("stuck")) return;
  if (window.LabIx) window.LabIx.refresca();
  if (window.LabIr) window.LabIr(tab, {resta: () => window.LabResta(d), senal: false});
  else tab.scrollIntoView();
};
(() => {
  const mini = d => {
    const fh = d.querySelector(":scope > .fh"), nav = d.querySelector(":scope > .fnav"); if (!fh || !nav || nav.querySelector(".fmini")) return;
    const ts = fh.querySelectorAll(".fh-t"); if (ts.length < 2) return;
    const crest = t => { const c = t.querySelector(".cr"); const x = c ? c.cloneNode(true) : document.createElement("i"); x.removeAttribute("data-t"); return x; };
    const el = (tag, txt) => { const x = document.createElement(tag); x.textContent = txt; return x; };
    const name = t => ((t.querySelector(".fh-n .nm-ct") || t.querySelector(".fh-n b") || {}).textContent || "").trim();   // en la barra, el corto
    const fc = fh.querySelector(".fh-c");
    const cen = fc ? [...fc.children].filter(x => !["SPAN", "SMALL"].includes(x.tagName)).map(x => x.textContent.trim()).filter(Boolean).join(" ") : "";
    const m = document.createElement("span"); m.className = "fmini"; m.setAttribute("aria-hidden", "true");
    const hora = fc ? (fc.textContent.match(/\b\d{1,2}:\d{2}\b/) || [""])[0] : "";
    m.append(crest(ts[0]), el("b", name(ts[0])), el("em", cen || hora || "–"), el("b", name(ts[1])), crest(ts[1]));
    nav.prepend(m);
  };
  document.querySelectorAll(".detail").forEach(mini);
  (window.__secIni = window.__secIni || []).push(d => { if (d.matches(".detail")) mini(d); });   // fichas que se montan al abrirlas
  const fichas = document.getElementsByClassName("detail");   // colección viva: no se recorre la página en cada paso
  const lee = () => { const out = []; let abh = null;
    for (const d of fichas) { if (d.hidden) continue;
      const nav = d.querySelector(":scope > .fnav"); if (!nav) continue;
      if (abh === null) abh = parseFloat(document.documentElement.style.getPropertyValue("--ab-h")) || 0;   // la escribe la barra
      const fh = d.querySelector(":scope > .fh"); out.push([nav, !!fh && fh.getBoundingClientRect().bottom < abh + 4]); }
    return out;
  };
  const pinta = l => l.forEach(([nav, on]) => { if (nav.classList.contains("stuck") !== on) nav.classList.toggle("stuck", on); });
  const check = () => pinta(lee());
  (window.__labSc = window.__labSc || []).push({lee, pinta});
  addEventListener("hashchange", () => setTimeout(check, 50));
})();
document.addEventListener("click", ev => {
  const b = ev.target.closest(".fnav button"); if (!b) return;
  const d = b.closest(".detail");
  d.querySelectorAll(".fnav button").forEach(x => x.setAttribute("aria-selected", x === b ? "true" : "false"));
  d.querySelectorAll(".ftab").forEach(t => { t.hidden = t.dataset.ft !== b.dataset.ft; });
  const cl = d.querySelector(".ftab:not([hidden]) .clasif:not([data-done])");
  if (cl && window.LabClasif) window.LabClasif(cl);
  const emb = d.querySelector(".ftab:not([hidden]) .arch-embed");
  if (emb && window.LabArchive && !emb.dataset.done) { emb.dataset.done = "1"; window.LabArchive.open(emb.dataset.mid, emb, {header: false}); }
  if (!ev.target.closest('.go-tab')) window.LabFtTop(d, false);
});
</script>
<script>
(function () {
  // 25/12/2026: al reordenar, cada jugador se desliza a su puesto y su cifra cuenta (window.LabFlip, futbol/anima.py)
  function apply(t) {
    const f = () => ordena(t);
    if (window.LabFlip) window.LabFlip(t.tBodies[0], f, r => (r.querySelector("a[href]") || r.cells[1]).getAttribute("href") || r.cells[1].textContent, r => r.querySelector("td.on")); else f();
  }
  function ordena(t) {
    // 21/12/2026: «Ver 25 más» abre las filas de 25 en 25 (antes «Ver todos» abría las 509 de golpe); `extra` es lo ya abierto
    const extra = +t.dataset.extra || 0, lim0 = +t.dataset.limit || 0, lim = lim0 ? lim0 + extra : 0, total = t.tBodies[0].rows.length;
    const k = +t.dataset.key, asc = t.dataset.asc === "1", all = lim ? lim >= total : false;
    const sec = t.closest(".st-sec"), sel = sec && sec.querySelector(".st-team"), team = sel ? sel.value : "";
    const tb = t.tBodies[0], rows = Array.from(tb.rows);
    rows.sort((a, b) => { const va = +a.cells[k].dataset.v, vb = +b.cells[k].dataset.v; return asc ? va - vb : vb - va; });
    let i = 0;
    rows.forEach(r => { tb.appendChild(r); const ok = !team || r.dataset.team === team; if (ok) i++;
      r.hidden = !ok || (lim && !team && i > lim); r.cells[0].textContent = ok ? i : ""; r.classList.toggle("pod", ok && i <= 3);
      Array.from(r.cells).forEach((c, j) => c.classList.toggle("on", j === k)); });
    t.querySelectorAll("th[data-k]").forEach(th => { const on = +th.dataset.k === k; th.classList.toggle("on", on); if (on) th.setAttribute("aria-sort", asc ? "ascending" : "descending"); else th.removeAttribute("aria-sort"); });
    const more = sec && sec.querySelector(".st-more"); if (more) { more.hidden = !lim || !!team || total <= lim0; more.dataset.menos = all ? "1" : ""; more.textContent = all ? "Ver menos" : "Ver " + Math.min(25, total - lim) + " más"; }
    if (t._col) t._col.value = String(k);
    if (sec) sec.querySelectorAll(".st-q button").forEach(b => b.setAttribute("aria-pressed", +b.dataset.q === k ? "true" : "false"));
  }
  function fijar() {      // la cabecera se queda fija al bajar si la tabla cabe entera (si hay que moverla de lado, no se puede)
    const ab = document.querySelector(".appbar");
    if (window.LabAbH) window.LabAbH();      // la barra que se comprime al bajar sabe cuánto mide lo que se ve (tema.JS_BARRA)
    else document.documentElement.style.setProperty("--ab-h", (ab && getComputedStyle(ab).position === "sticky" ? ab.offsetHeight : 0) + "px");
    const W = [...document.querySelectorAll(".tblw")].filter(w => w.querySelector("table.sortt") && w.offsetWidth);
    W.forEach(w => w.classList.remove("fit"));      // se miden todas juntas y luego se cambian (23/12/2026)
    const cabe = W.map(w => w.scrollWidth <= w.clientWidth + 1); W.forEach((w, i) => { if (cabe[i]) w.classList.add("fit"); });
  }
  window.LabFijar = fijar;
  document.querySelectorAll("table.sortt").forEach(t => {      // en móvil solo cabe una columna: se elige en un desplegable
    const ths = Array.from(t.querySelectorAll("th[data-k]"));
    ths.forEach(th => { const k = +th.dataset.k, cs = Array.from(t.tBodies[0].rows).map(r => r.cells[k]);      // barra de cada celda: su valor frente al mayor de la columna
      const val = c => { const v = Math.abs(+c.dataset.v); return v < 1e8 ? v : 0; }, mx = Math.max(0, ...cs.map(val));
      cs.forEach(c => c.style.setProperty("--b", mx ? (val(c) / mx).toFixed(3) : "0")); });
    if (ths.length > 1) { const s = document.createElement("select"); s.className = "st-col"; s.setAttribute("aria-label", "Dato que se enseña");
      ths.forEach(th => { const o = document.createElement("option"); o.value = th.dataset.k; o.textContent = th.title || th.textContent.trim(); s.appendChild(o); });
      s.addEventListener("change", () => { t.dataset.key = s.value; t.dataset.asc = "0"; apply(t); });
      (t.closest(".tblw") || t).before(s); t._col = s; }
    apply(t); });
  document.addEventListener("click", ev => {
    const th = ev.target.closest("table.sortt th[data-k]");
    if (th) { const t = th.closest("table"); const k = +th.dataset.k; t.dataset.asc = (+t.dataset.key === k && t.dataset.asc !== "1") ? "1" : "0"; t.dataset.key = k; apply(t); return; }
    const q = ev.target.closest(".st-q button");
    if (q) { const t = q.closest(".st-sec").querySelector("table.sortt"); t.dataset.key = q.dataset.q; t.dataset.asc = "0"; apply(t); return; }
    const m = ev.target.closest(".st-more");
    if (m) { const t = m.closest(".st-sec").querySelector("table.sortt"), abre = !m.dataset.menos;
      t.dataset.extra = abre ? String((+t.dataset.extra || 0) + 25) : "0"; apply(t);
      if (!abre) m.closest(".st-sec").scrollIntoView({block: "start"}); }
  });
  document.addEventListener("change", ev => { const s = ev.target.closest(".st-team"); if (s) apply(s.closest(".st-sec").querySelector("table.sortt")); });
  fijar(); addEventListener("resize", fijar);
  if (window.ResizeObserver) { let av = 0; const ro = new ResizeObserver(() => { cancelAnimationFrame(av); av = requestAnimationFrame(fijar); });
    document.querySelectorAll(".tblw").forEach(w => { if (w.querySelector("table.sortt")) ro.observe(w); }); }
})();
</script>
<script>
document.addEventListener("click", ev => {
  const st = ev.target.closest(".stad.lnk, .ph-hero.lnk"); if (!st || ev.target.closest("a")) return;
  location.hash = st.dataset.href;
});
document.addEventListener("keydown", ev => {
  const st = ev.target.closest && ev.target.closest(".stad.lnk, .ph-hero.lnk");
  if (st && ev.target === st && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); location.hash = st.dataset.href; }
});
</script>
<script>
(() => {
  const sel = document.getElementById("jsel"); if (!sel) return;
  const blocks = Array.from(document.querySelectorAll(".jd"));
  const btn = d => document.querySelector(`.jnav button[data-d="${d}"]`);
  const show = v => {
    blocks.forEach(b => { if (b.dataset.jd === v && window.LabSec) window.LabSec.jornada(b); b.hidden = b.dataset.jd !== v; });   // las ocultas viajan como texto
    sel.value = v;
    const t = document.getElementById("jtitle"); if (t) t.innerHTML = "Jornada <b>" + (parseInt(v, 10) || "") + "</b>";
    const ch = document.querySelector("#clasificacion .cl-hoy"); if (ch) ch.hidden = !now || !now.dataset.j || v === now.dataset.j;   // B6: otra jornada, la tabla sigue siendo la de hoy
    const i = sel.selectedIndex;
    btn(-1).disabled = i <= 0; btn(1).disabled = i >= sel.options.length - 1;
    if (now) now.hidden = !now.dataset.j || v === now.dataset.j;
  };
  const now = document.querySelector(".jnow");
  sel.addEventListener("change", () => show(sel.value));
  document.querySelectorAll(".jnav button[data-d]").forEach(b => b.addEventListener("click", () => {
    const i = sel.selectedIndex + Number(b.dataset.d);
    if (i >= 0 && i < sel.options.length) show(sel.options[i].value);
  }));
  if (now) now.addEventListener("click", () => {
    if ([...sel.options].some(o => o.value === now.dataset.j)) show(now.dataset.j);
    sel.focus({ preventScroll: true });
  });
  show(sel.value);
  // «#jornada-16» (la Portada, «Ver la jornada» de «Así fue la jornada»): abre esa jornada y no la de esta semana (20/12/2026)
  const pide = () => { const mm = /^#jornada-(\d+)$/.exec(location.hash); if (mm && [...sel.options].some(o => o.value === mm[1]) && sel.value !== mm[1]) show(mm[1]); };
  pide(); addEventListener("hashchange", pide);
  { const t0 = Date.now(), h0 = location.hash;
    const vig = setInterval(() => { if (location.hash !== h0) pide(); if (Date.now() - t0 > 8000) clearInterval(vig); }, 120); }
})();
</script>
"""
JORNADAS_JS += RELDATE_JS


ARCHIVE_JS = (config.ROOT / "futbol" / "archive_view.js").read_text(encoding="utf-8")

JS = r"""
<script>
(() => {
  const home = document.getElementById("inicio");
  // «Volver» (22/12/2026): un solo sistema. Cada entrada del historial lleva history.state = {lab: su posición, de: la
  // entrada de origen, dv: su pestaña, et: el texto del enlace, hr: su #}; al salir de una entrada se guarda en memoria por
  // dónde iba (altura, pestaña del partido, jornada elegida y, en jugador y archivo, sus nodos) y al volver se pone igual.
  // «Volver» hace history.back(), así que es lo mismo que el botón Atrás del navegador.
  const ent = {}, conNodos = [];
  let act = 0, sinEstado = false, pend = null, clicNav = 0, ultVolver = 0, hubo = false, forzar = 0, turno = 0;
  const estado = () => { try { const s = history.state; return !sinEstado && s && typeof s.lab === "number" ? s : null; } catch (e) { return null; } };
  const escribe = s => { try { history.replaceState(s, ""); sinEstado = false; } catch (e) { sinEstado = true; } };
  const fichaAbierta = () => { for (const d of document.getElementsByClassName("detail")) if (!d.hidden) return d; return null; };
  const foto = () => {
    const d = fichaAbierta(), b = d && d.querySelector('.fnav [aria-selected="true"]'), t = document.querySelector('.tabs a[aria-current="page"]');
    return {t: Date.now(), y: Math.round(scrollY), ft: b ? b.dataset.ft : null, v: window.__lastView || "jornada", tab: t ? t.dataset.view : null,
      sel: ["jsel", "asel"].map(k => { const s = document.getElementById(k); return s ? s.value : null; })};
  };
  const guardaEstado = f => { const e = ent[act]; if (e && estado() && estado().lab === act) escribe({...e.st, y: f.y, ft: f.ft, v: f.v, tab: f.tab, sel: f.sel}); };
  // lo que ya estaba a la vista no vuelve a entrar animado al volver (y no descoloca la altura)
  const quietas = el => { if (el && el.getAnimations) el.getAnimations({subtree: true}).forEach(a => { try { if (a.effect.getComputedTiming().iterations !== Infinity) a.finish(); } catch (e) {} }); };
  // coloca la página y lo repite mientras termina de pintarse (fotos y letras empujan lo de abajo), salvo que quien lee ya se
  // haya movido o se haya ido a otro sitio
  function coloca(pon, veces = [60, 250, 700, 1500]) {
    const t = ++turno;
    let tocado = false;
    const quieto = () => { tocado = true; };
    ["wheel", "touchstart", "keydown", "mousedown"].forEach(k => addEventListener(k, quieto, {once: true, passive: true}));
    const otra = () => { if (!tocado && t === turno) pon(); };
    pon(); requestAnimationFrame(otra); veces.forEach(ms => setTimeout(otra, ms));
    if (document.readyState !== "complete") addEventListener("load", otra, {once: true});
    if (document.fonts && document.fonts.ready && document.fonts.status !== "loaded") document.fonts.ready.then(otra);
  }
  // una ficha (partido, equipo, jugador, entrenador) se abre siempre arriba del todo (9/12/2026)
  const arriba = () => coloca(() => { if (scrollY) window.scrollTo(0, 0); });
  const ancla = el => coloca(() => { if (!el.closest("[hidden]")) el.scrollIntoView(); }, [250, 700, 1500, 3000]);
  const restaura = (s, cont) => {
    ["jsel", "asel"].forEach((k, i) => { const sel = document.getElementById(k), v = s.sel && s.sel[i];
      if (sel && v != null && sel.value !== v) { sel.value = v; sel.dispatchEvent(new Event("change", {bubbles: true})); } });
    const b = s.ft && cont && cont.querySelector('.fnav [data-ft="' + s.ft + '"]');
    if (b && b.getAttribute("aria-selected") !== "true") b.click();
    pend = null;
    quietas(cont || home);
    coloca(() => window.scrollTo({top: s.y || 0, behavior: "instant"}));
  };
  // adónde se vuelve, dicho: «Volver al partido», «Volver al Athletic», «Volver a la jornada»…
  const TAB = {jornada: "a la jornada", apuestas: "a Apuestas", temporada: "a Temporada", estadisticas: "a Estadísticas", equipos: "a Equipos", interno: "a Interno"};
  const origen = o => {
    const f = o.id.startsWith("j/") || o.id.startsWith("a/"), el = f ? null : document.getElementById(o.id);
    if (!f && !(el && el.classList.contains("detail")))
      return {et: "Volver " + (TAB[o.v] || TAB.jornada), dv: o.v, hr: o.id && o.id !== "inicio" ? o.h : "#v-" + o.v};
    let a = "al partido";
    if (o.id.startsWith("j/")) a = window.LF_J ? "a la jugadora" : "al jugador";
    else if (el && el.classList.contains("coach")) a = "al entrenador";
    else if (el && el.classList.contains("team")) { const n = el.querySelector("h2"), c = n && n.querySelector(".nm-ct");   // el nombre corto (el h2 lleva los dos)
      a = el.dataset.al || "a " + (c || n ? (c || n).textContent.trim() : "el equipo"); }
    else if (el && el.classList.contains("ref")) a = "al árbitro";
    else if (el && el.classList.contains("cpa")) a = "a Cómo puede acabar";
    return {et: "Volver " + a, dv: o.v, hr: o.h};
  };
  // quien llega desde otra página nuestra (servidor propio) vuelve a ella
  const FUERA = {"": "la Portada", primera: "Primera", segunda: "Segunda", ligaf: "Liga F", quiniela: "la Quiniela"};
  const fuera = () => { try { const u = new URL(document.referrer);
    return u.origin === location.origin && u.pathname !== location.pathname ? FUERA[u.pathname.split("/")[1] || ""] || null : null; } catch (e) { return null; } };
  const vuelta = cont => {
    const st = (ent[act] || {}).st || {};
    cont.querySelectorAll(":scope > a.back").forEach(a => {
      if (a.dataset.h0 === undefined) { a.dataset.h0 = a.getAttribute("href"); a.dataset.t0 = a.innerHTML; }
      a.setAttribute("href", st.de != null ? st.hr : a.dataset.h0);
      const txt = st.de != null ? st.et : st.fuera ? "Volver a " + st.fuera : null;
      const h = txt ? '<i class="fl">←</i> ' + txt.replace(/&/g, "&amp;").replace(/</g, "&lt;") : a.dataset.t0;
      if (a.innerHTML !== h) a.innerHTML = h;
    });
  };
  window.LabVuelta = vuelta;   // las fichas que se dibujan al abrirlas (jugador, archivo) la llaman al pintarse
  document.addEventListener("click", ev => {
    if (!ev.target.closest) return;
    const a = ev.target.closest("a.back");
    if (!a) {
      if (ev.target.closest("a[href], .crl, .lnk")) { pend = foto(); clicNav = pend.t; guardaEstado(pend); }
      return;
    }
    const st = (ent[act] || {}).st;
    if (!st || (st.de == null && !st.fuera) || ev.ctrlKey || ev.metaKey || ev.shiftKey) return;   // sin origen: el enlace de siempre
    ev.preventDefault();
    if (Date.now() - ultVolver < 450) return;   // un doble toque no salta dos veces
    ultVolver = Date.now();
    pend = foto(); guardaEstado(pend);
    if (st.s) { forzar = st.o; location.hash = st.hr; return; }
    hubo = false; history.back();
    // si el historial no responde (iframe): en dos tiempos, para que un popstate que ya está en cola llegue antes
    setTimeout(() => setTimeout(() => { if (!hubo && st.de != null) { forzar = st.o; location.hash = st.hr; } }, 100), 250);
  }, true);
  addEventListener("popstate", () => {
    hubo = true;
    // pulsar el enlace de donde ya se está deja la entrada sin número: se le devuelve
    if (!estado() && ent[act] && location.hash === ent[act].h) { escribe(ent[act].st); return; }
    if (!pend || Date.now() - pend.t > 600) pend = foto();
  });
  addEventListener("pagehide", () => guardaEstado(foto()));
  const show = mismaEntrada => {
    let id = decodeURIComponent(location.hash.slice(1));
    // enlaces compartidos (ver JS_NAV en tema.py): #j-<id> es la ficha de un jugador y #x-<hex>, un partido del archivo
    if (/^j-\d+$/.test(id)) id = "j/" + id.slice(2);
    else if (/^x-(?:[0-9a-f]{2})+$/.test(id)) { try { id = new TextDecoder().decode(new Uint8Array(id.slice(2).match(/../g).map(h => parseInt(h, 16)))); } catch (e) {} }
    // un enlace guardado antes del partido (la Quiniela, uno compartido) lleva a la ficha del partido ya jugado
    const hay = window.LabSec ? window.LabSec.hay : x => !!document.getElementById(x);   // la ficha puede seguir en su <template>
    if (id && !hay(id) && hay(id + "-final")) id += "-final";
    if (window.LabSec) { if (window.LabSec.pendiente(id)) { window.LabSec.espera(); return; } window.LabSec.quita(); }   // aún no ha llegado: se abre al terminar de cargar
    // qué entrada es: la de history.state; sin número, una nueva (o, si el historial no deja escribir, la de la pila en memoria)
    const st0 = estado(), clic = Date.now() - clicNav < 1000;
    let n = st0 ? st0.lab : 0, nueva = false;
    if (!n && mismaEntrada === true && act) n = act;
    if (!n && sinEstado && !clic) n = ent[act - 1] && ent[act - 1].id === id ? act - 1 : ent[act + 1] && ent[act + 1].id === id ? act + 1 : 0;
    if (!n) { n = act + 1; nueva = true; }
    if (n === act && ent[act] && ent[act].id === id) { pend = null; return; }
    const sale = n !== act && ent[act];
    if (sale) {   // por dónde iba en la entrada que se deja
      Object.assign(sale, pend && Date.now() - pend.t < 1500 ? pend : foto());
      const h = sale.id.startsWith("j/") ? document.getElementById("jugador-ver") : sale.id.startsWith("a/") ? document.getElementById("archivo-ver") : null;
      if (h && h.querySelector("a.back")) {
        sale.nodos = [...h.childNodes]; sale.jp = window.__jpSc;
        const i = conNodos.indexOf(sale); if (i >= 0) conNodos.splice(i, 1);
        conNodos.push(sale); if (conNodos.length > 8) delete conNodos.shift().nodos;
      }
    }
    pend = null; turno++;
    let e = ent[n] && ent[n].id === id ? ent[n] : null, st, vuelve = !nueva && n !== act;
    if (nueva) {
      for (const k in ent) if (+k >= n) delete ent[k];
      const o = ent[forzar];
      if (forzar && o && o.id === id) { st = {...o.st, lab: n, s: 1}; e = {...o}; vuelve = true; }   // vuelta sin historial
      else st = act && ent[act] ? {lab: n, de: ent[act].id, o: act, ...origen(ent[act])} : {lab: n, de: null, fuera: fuera()};
      escribe(st);
    } else {
      st = e ? e.st : st0 ? {...st0} : {...(ent[n] || {}).st, lab: n};
      if (!st0 || (n === act && mismaEntrada === true)) escribe(st);
    }
    forzar = 0; clicNav = 0;
    const s = e && e.y !== undefined ? e : st0 && st0.y !== undefined ? st0 : null;   // st0: lo guardado en el historial (tras recargar)
    const volver = !!s && vuelve;
    delete st.y; delete st.ft; delete st.v; delete st.tab; delete st.sel;
    ent[n] = e = e || {id}; e.id = id; e.h = location.hash; e.st = st; act = n;
    document.querySelectorAll(".detail").forEach(d => { d.hidden = true; });
    const tabs = v => document.querySelectorAll(".tabs a").forEach(a => a.setAttribute("aria-current", a.dataset.view === v ? "page" : "false"));
    if (id.startsWith("j/") || id.startsWith("a/")) {   // ficha de jugador o partido del archivo (se cargan al abrirlas)
      const esJ = id[0] === "j", v = document.getElementById(esJ ? "jugador-ver" : "archivo-ver");
      home.hidden = true; v.hidden = false;
      if (volver && s.tab) tabs(s.tab);
      else if (esJ && !document.querySelector('.tabs a[aria-current="page"]')) tabs("equipos");   // enlace directo a un jugador: pestaña Equipos
      if (volver && e.nodos) {   // los mismos nodos que se dejaron, con sus filtros y desplegables como estaban
        v._t = (v._t || 0) + 1; v.replaceChildren(...e.nodos); if (esJ) window.__jpSc = e.jp; vuelta(v); restaura(s, v); return;
      }
      if (!volver) arriba();
      const p = esJ ? window.LabPlayer && window.LabPlayer.open(id.slice(2), v) : window.LabArchive && window.LabArchive.open(id.slice(2), v, {});
      if (volver) { const t = ++turno; Promise.resolve(p).then(() => { if (t === turno) restaura(s, v); }); }
      return;
    }
    const target = id && (window.LabSec ? window.LabSec(id) : document.getElementById(id));
    if (target && target.classList.contains("detail")) {
      home.hidden = true; target.hidden = false; if (!volver) arriba(); vuelta(target);
      // la pestaña de la ficha: equipo y entrenador, Equipos; partido, Jornada (también al entrar por un enlace directo)
      tabs(target.classList.contains("team") || target.classList.contains("coach") ? "equipos" : target.classList.contains("cpa") ? "temporada" : "jornada");
      const lz = target.querySelector(".lu-lazy");      // ficha corta: los onces en el campo se cargan al abrirla
      if (lz && !lz.dataset.done) {
        lz.dataset.done = "1";
        window.LabOnces = window.LabOnces || window.LabDatos("onces/" + window.LAB_TEMPORADA + ".json");
        window.LabOnces.then(d => { const h = d[lz.dataset.m]; if (h) { lz.innerHTML = h; if (window.LabPC) window.LabPC.init(lz); } }).catch(() => { window.LabOnces = null; delete lz.dataset.done; });
      }
      const emb = target.querySelector(".arch-embed");
      if (emb && window.LabArchive && !emb.dataset.done) { emb.dataset.done = "1"; window.LabArchive.open(emb.dataset.mid, emb, {header: false}); }
      if (volver) restaura(s, target);
    } else {
      home.hidden = false;
      const views = document.querySelectorAll(".view");
      let v = id.startsWith("v-") ? id.slice(2) : ((volver && s.v) || window.__lastView || "jornada");
      if (["modelo", "lectura", "resultados", "archivo"].includes(v)) v = "interno";   // Resultados, Lectura y Archivo viven ahora en Interno
      if (![...views].some(x => x.dataset.view === v)) v = "jornada";
      if (id && !id.startsWith("v-") && id !== "inicio") {      // ancla dentro de una vista
        const el = document.getElementById(id); const host = el && el.closest(".view"); if (host) v = host.dataset.view;
      }
      if (volver && s.v) v = s.v;
      window.__lastView = v;
      views.forEach(x => { x.hidden = x.dataset.view !== v; });
      tabs(v);
      if (volver) restaura(s, null);
      else if (/^jornada-\d+$/.test(id)) window.scrollTo(0, 0);   // 21/12/2026: «Ver la jornada» (Temporada, Portada) deja arriba el selector de jornada
      else if (id && !id.startsWith("v-") && id !== "inicio") { const el = document.getElementById(id); if (el) ancla(el); }
      else if (act > 1 || id) arriba();   // «Todos los partidos»: el navegador baja por su cuenta al ancla #inicio
    }
  };
  if ("scrollRestoration" in history) history.scrollRestoration = "manual";
  window.addEventListener("hashchange", () => show());
  show();
  // 14/12/2026: desde la Portada, claude.ai abre el panel y le pone el ancla después (sin «hashchange»), así que se quedaba
  // en la Jornada; durante los primeros segundos se mira si el ancla cambia y, si cambia, se abre lo que pide
  { let h0 = location.hash; const t0 = Date.now();
    addEventListener("hashchange", () => { h0 = location.hash; });
    // (con un respiro: si es una navegación normal, su «hashchange» ya está en cola y llega antes)
    const vigila = setInterval(() => { if (location.hash !== h0) setTimeout(() => { if (location.hash !== h0) { h0 = location.hash; show(true); } }, 60); if (Date.now() - t0 > 8000) clearInterval(vigila); }, 120); }
  // los escudos llevan a la ficha de su equipo (si está en este panel)
  // salvo dentro de una casilla de «Sus partidos» (a.tz): la casilla entera abre el partido
  const hayT = window.LabSec ? window.LabSec.hay : x => !!document.getElementById(x);
  const escudos = root => root.querySelectorAll("[data-t]").forEach(c => { if (!c.classList.contains("crl") && !c.closest("a.tz") && hayT(c.dataset.t)) { c.classList.add("crl"); c.setAttribute("title", "Ver la ficha del equipo"); } });
  escudos(document); (window.__secIni = window.__secIni || []).push(escudos);   // y en cada ficha que se monta al abrirla
  document.addEventListener("click", ev => {
    const c = ev.target.closest(".crl[data-t]");
    if (!c) return;
    ev.preventDefault(); ev.stopPropagation();
    location.hash = c.dataset.t;
  }, true);
})();
</script>
<script>
(() => {
  // «Tu cuota»: valor esperado con la cuota que ve el usuario en su casa
  document.addEventListener("input", ev => {
    const inp = ev.target.closest(".mine input"); if (!inp) return;
    const box = inp.closest(".mine"), out = box.querySelector("output"), p = parseFloat(box.dataset.p);
    const q = parseFloat(String(inp.value).replace(",", "."));
    box.classList.remove("good", "bad", "even");
    if (!(q > 1)) { out.textContent = ""; return; }
    const ev_ = p * q - 1, pc = Math.round(Math.abs(ev_) * 100), min = (1 / p).toFixed(2);
    const short = box.classList.contains("compact");
    if (ev_ >= 0.03) { box.classList.add("good"); out.textContent = short ? `✓ +${pc}%` : `✓ Merece la pena: +${pc}% de valor esperado (mínimo ${min})`; }
    else if (ev_ > -0.03) { box.classList.add("even"); out.textContent = short ? "≈ justa" : `≈ Cuota justa: ni ganas ni pierdes a la larga (mínimo ${min})`; }
    else { box.classList.add("bad"); out.textContent = short ? `✗ −${pc}%` : `✗ No compensa: −${pc}% esperado. Necesitas al menos ${min}`; }
  });
  const ctxOf = card => { const g = document.querySelector(`.gen[data-gen="${card.dataset.lad}"]`);
    return g ? {mid: g.dataset.mid, fam: g.dataset.fam} : {}; };
  // Guardar la cuota de bet365 que apunta el usuario: el modelo aprende el margen de bet365
  let dbp = null;
  const getDb = () => (dbp = dbp || (window.claude && claude.use ? claude.use("db").catch(() => null) : Promise.resolve(null)));
  document.addEventListener("change", async ev => {
    const inp = ev.target.closest(".mine input"); if (!inp) return;
    const box = inp.closest(".mine"), q = parseFloat(String(inp.value).replace(",", ".")), p = parseFloat(box.dataset.p);
    if (!(q > 1.01 && q < 200) || !box.dataset.fam || box.dataset.saved === String(q)) return;
    const db = await getDb(); if (!db) return;
    try {
      await db.collection("cuotas").add({mid: box.dataset.mid || "", sel: box.dataset.sel || "", fam: box.dataset.fam,
        p: Math.round(p * 10000) / 10000, q, t: new Date().toISOString()});
      box.dataset.saved = String(q);
      const out = box.querySelector("output"); out.textContent += " · guardada, el modelo aprende de ella";
    } catch (_) { /* sin permiso o sin conexión: el veredicto sigue funcionando */ }
  });
  const LAD = {}, hecho = new WeakSet();   // en todo el documento al cargar y en cada ficha que se monta al abrirla
  const leeLad = root => root.querySelectorAll('script[id^="lad-"]').forEach(sc => { if (LAD[sc.id.slice(4)]) return; try { LAD[sc.id.slice(4)] = JSON.parse(sc.textContent); } catch (_) {} });
  const pct = p => "";   // sin palabras de probabilidad: todo lo que se recomienda ya es probable
  const esc = s => String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const keyset = o => o.legs.map(l => l[0]).sort().join("|");
  // cada selección: [clave, probabilidad, texto que se enseña]
  const legsHtml = legs => legs.map(l => `<div class="leg"><span>${esc(l[2] || l[0])}</span><span class="num">${pct(l[1])}` +
    `<button type="button" class="leg-x" data-key="${esc(l[0])}" title="Quitar esta selección" aria-label="Quitar ${esc(l[2] || l[0])}">✕</button></span></div>`).join("");
  const visDe = (data, root) => { const v = {};
    data.forEach(st => st.o.forEach(o => o.legs.forEach(l => { v[l[0]] = l[2] || l[0]; })));
    if (root) root.querySelectorAll(".leg").forEach(d => { const x = d.querySelector(".leg-x"), t = d.querySelector("span"); if (x && t) v[x.dataset.key] = t.textContent; });
    return v; };
  const comboHtml = (o, eyebrow, ctx = {}) => `<div class="combo-head"><span class="eyebrow">${eyebrow}</span></div>
    <div class="combo-head"><span class="big">${pct(o.prob)}</span></div>
    ${legsHtml(o.legs)}
    `;
  const clean = (o, ex) => !o.legs.some(l => ex.has(l[0]));
  const exHtml = (box, ex, redraw, vis = {}) => {
    box.innerHTML = [...ex].map(k => `<button type="button" title="Volver a permitir" data-k="${esc(k)}">${esc(vis[k] || k)}</button>`).join("");
    box.querySelectorAll("button").forEach(b => b.addEventListener("click", () => { ex.delete(b.dataset.k); redraw(); }));
  };

  // Combinadas recomendadas: cambiar por otra del mismo tramo o quitar una selección
  const combos = root => root.querySelectorAll(".combo[data-lad]").forEach(card => {
    const data = LAD[card.dataset.lad]; if (!data || hecho.has(card)) return;
    hecho.add(card);
    const lo = parseFloat(card.dataset.lo), hi = parseFloat(card.dataset.hi);
    const body = card.querySelector(".cb-body"), orig = body.innerHTML, msg = card.querySelector(".cb-msg");
    const origKeys = [...body.querySelectorAll(".leg-x")].map(b => b.dataset.key), vis = visDe(data, body);
    const origKey = origKeys.slice().sort().join("|");
    const seen = new Set([origKey]), pool = [];
    data.flatMap(st => st.o).filter(o => o.odds >= lo && o.odds < hi * 1.0001).sort((a, b) => b.prob - a.prob)
      .forEach(o => { const k = keyset(o); if (!seen.has(k)) { seen.add(k); pool.push(o); } });
    const ex = new Set(); let idx = -1;
    const avail = () => pool.filter(o => clean(o, ex));
    const draw = () => {
      const okOrig = !origKeys.some(k => ex.has(k)), list = avail();
      if (idx === -1 && !okOrig) idx = 0;
      if (idx >= list.length) idx = okOrig ? -1 : 0;
      if (idx === -1) { body.innerHTML = orig; msg.textContent = list.length ? `${list.length} opciones más con esta cuota` : ""; }
      else if (!list.length) { body.innerHTML = orig; msg.textContent = "No hay otra combinada en este tramo sin esa selección."; }
      else { body.innerHTML = comboHtml(list[idx], `${esc(card.dataset.name)} · alternativa ${idx + 1}/${list.length} · cuota ${lo.toFixed(2).replace(".", ",")}–${hi.toFixed(2).replace(".", ",")}`,
             ctxOf(card));
             msg.textContent = ""; }
      card.querySelector(".cb-reset").hidden = idx === -1 && !ex.size;
      exHtml(card.querySelector(".cb-ex"), ex, draw, vis);
    };
    card.querySelector(".cb-swap").addEventListener("click", () => { idx++; draw(); });
    card.querySelector(".cb-reset").addEventListener("click", () => { ex.clear(); idx = -1; draw(); });
    body.addEventListener("click", ev => { const b = ev.target.closest(".leg-x"); if (!b) return; ex.add(b.dataset.key); idx = 0; draw(); });
    msg.textContent = pool.length ? `${pool.length} opciones más con esta cuota` : "";
  });

  // Generador a la carta
  const gens = root => root.querySelectorAll(".gen").forEach(g => {
    const data = LAD[g.dataset.gen]; if (!data || !data.length || hecho.has(g)) return;
    hecho.add(g);
    const input = g.querySelector("input"), out = g.querySelector(".gen-out"), mark = g.querySelector(".gen-meter i");
    const btn = a => g.querySelector(`[data-act="${a}"]`);
    const near = t => data.reduce((b, x, i) => Math.abs(Math.log(x.t / t)) < Math.abs(Math.log(data[b].t / t)) ? i : b, 0);
    const ex = new Set(), vis = visDe(data);
    let i = near(2.5), j = 0;
    const show = () => {
      const st = data[i], opts = st.o.filter(o => clean(o, ex));
      input.value = st.t.toFixed(2).replace(/0$/, "").replace(".", ",");   // cifras con coma (repaso del 18/12/2026)
      mark.style.left = (100 * i / Math.max(1, data.length - 1)) + "%";
      btn("down").disabled = i === 0; btn("up").disabled = i === data.length - 1;
      btn("alt").disabled = opts.length < 2;
      btn("alt").textContent = opts.length > 1 ? `Otra opción (${(j % opts.length) + 1}/${opts.length})` : "Otra opción";
      exHtml(g.querySelector(".cb-ex"), ex, show, vis);
      if (!opts.length) { out.innerHTML = `<p class="note">No hay combinada a esta cuota sin las selecciones quitadas. Prueba otra cuota o vuelve a permitir alguna.</p>`; return; }
      const o = opts[j % opts.length];
      const risk = o.prob >= 0.55 ? "riesgo bajo" : o.prob >= 0.4 ? "riesgo medio-bajo" : o.prob >= 0.28 ? "riesgo medio" :
        o.prob >= 0.18 ? "riesgo alto" : "riesgo muy alto";
      out.innerHTML = `<div class="combo">${comboHtml(o, `A la carta · ${risk} · ${o.legs.length} selecciones`, {mid: g.dataset.mid, fam: g.dataset.fam})}</div>`;
    };
    out.addEventListener("click", ev => { const b = ev.target.closest(".leg-x"); if (!b) return; ex.add(b.dataset.key); j = 0; show(); });
    btn("down").addEventListener("click", () => { if (i > 0) { i--; j = 0; show(); } });
    btn("up").addEventListener("click", () => { if (i < data.length - 1) { i++; j = 0; show(); } });
    btn("alt").addEventListener("click", () => { j++; show(); });
    input.addEventListener("change", () => { const v = parseFloat(String(input.value).replace(",", ".")); if (v > 1) { i = near(v); j = 0; show(); } });
    show();
  });
  const prepara = root => { leeLad(root); combos(root); gens(root); };
  prepara(document); (window.__secIni = window.__secIni || []).push(prepara);
})();
</script>
"""


SNAP = config.RAW_DIR / "cache" / "last_report.pkl"


def save_snapshot(res: dict) -> None:
    """Guarda la predicción que pinta el panel. Se llama en cada predicción completa para que el panel
    rápido nunca enseñe números más viejos que los últimos guardados."""
    import pickle
    from .features import LAST
    try:
        SNAP.parent.mkdir(parents=True, exist_ok=True)
        with SNAP.open("wb") as fh:
            pickle.dump({"res": {k: v for k, v in res.items() if k not in ("ml", "dc")},
                         "last": {k: LAST.get(k) for k in ("an", "lineups", "out_players")}}, fh,
                        protocol=pickle.HIGHEST_PROTOCOL)
    except Exception as ex:
        print(f"[aviso] no se guardó la instantánea del panel: {ex}")


def _nombres_instantanea(res: dict, an) -> None:
    """La predicción guardada puede llevar el nombre que ESPN daba a un jugador en su último partido: se le pone el suyo
    («Javier Guerra», no «Javi Guerra»), sin tocar ningún número (23/12/2026)."""
    al = nombres.alias()
    try:
        J = res.get("players")
        if al and J is not None and "jugador" in J:
            T_ = res["target"].set_index("match_id") if "target" in res else None
            eq = lambda m, s: "" if T_ is None or m not in T_.index else T_.home[m] if s == "home" else T_.away[m]
            lado = "team_side" if "team_side" in J else "side"
            res["players"] = J.assign(jugador=[al.get((eq(m, s), n), n) for m, s, n in zip(J.match_id, J[lado], J.jugador)])
        if an is not None:
            from .analysis import _un_nombre_por_id
            _un_nombre_por_id(an, db.load_table("player_stats"))
    except Exception as ex:
        print(f"[aviso] nombres de la predicción guardada: {ex}")


def snapshot_is_current() -> bool:
    """¿La instantánea del panel corresponde a la última predicción en vivo guardada?"""
    import pickle
    try:
        with SNAP.open("rb") as fh:
            rid = pickle.load(fh)["res"].get("run_id", "")
        last = db.query("SELECT run_id FROM runs WHERE kind='live' ORDER BY created_at DESC LIMIT 1")
        return last.empty or last.run_id.iloc[0] == rid
    except Exception:
        return False


_re_int = re.compile(r"<!--INT-->.*?<!--/INT-->", re.S)
# Un solo panel, con la pestaña Interno dentro (pedido el 7/12/2026 para no compilar ni publicar dos veces). El día que
# se monte la web se pone a False: la salida pública vuelve a ir sin lo que hay entre las marcas INT y la completa se
# escribe aparte en `interno/panel.html`.
PANEL_UNICO = False   # 18/12/2026: Interno sale de los paneles; la versión completa se publica en una página aparte, solo del dueño

# Fichas montadas al abrirlas (punto 29, aprobado el 11/12/2026) y, desde el 22/12/2026, como texto al final del documento
# junto con las jornadas ocultas: ver futbol/diferido.py.
FICHAS_DIFERIDAS = True


def build_report(days_ahead: int = 10, lo: float = 2.0, hi: float = 4.0, res: dict | None = None,
                 fast: bool = False) -> str:
    """Genera el panel. `res`: predicción ya calculada (prepartido, una sola pasada).
    `fast`: re-pinta con la última predicción guardada (p. ej. tras escribir una previa), sin recalcular."""
    import pickle
    from .features import LAST
    matches = db.load_matches()
    MATCHES_REF["m"] = matches
    try:   # quién lleva ficha de árbitro (c5, 18/12/2026): antes de montar cabeceras, para que su nombre se pueda pulsar
        _arb.preparar(matches)
    except Exception as ex:
        print(f"[aviso] árbitros: {ex}")
    if fast and SNAP.exists() and not snapshot_is_current():
        print("[aviso] hay una predicción guardada más reciente que la del panel: se recalcula todo")
        fast = False
    if fast and SNAP.exists():
        with SNAP.open("rb") as fh:
            snap = pickle.load(fh)
        res = snap["res"]
        LAST.update(snap["last"])
        _nombres_instantanea(res, LAST.get("an"))
        if "target" in res:   # la instantánea puede ser anterior a algún resultado
            done = set(matches[matches.played].match_id)
            res["target"] = res["target"][~res["target"].match_id.isin(done)]
        if "target" in res and res["target"].empty:   # la instantánea era de un prepartido ya jugado (parón): se recalcula
            print("[aviso] los partidos de la predicción guardada ya se han jugado: se recalcula con la jornada siguiente")
            fast, res = False, None
    if not (fast and SNAP.exists()):
        recap.settle_pending(matches)
        if res is None:
            res = engine.predict_upcoming(days_ahead=days_ahead, store=True, lo=lo, hi=hi)
        save_snapshot(res)
    if "target" in res and len(res["target"]):   # fecha y hora del calendario actual (la predicción pudo hacerse antes de
        T_ = res["target"].copy()                 # que se confirmara el horario)
        cur = matches.set_index("match_id")
        for col in ("date", "time", "matchday"):   # y la jornada: en Segunda manda el calendario oficial al ingerir
            if col in T_ and col in cur:
                nuevo = T_.match_id.map(cur[col])
                T_[col] = nuevo.where(nuevo.notna(), T_[col])
        res["target"] = T_
    from . import analyst
    res["analyst"] = {k: _doc_publico(v) for k, v in (analyst.latest_pre_kickoff(matches) or {}).items()}
    try:
        res["autopsy"] = analyst.autopsy(matches)
    except Exception:
        res["autopsy"] = None
    bt = db.load_predictions("backtest")
    mkp = evaluate.market_probs(matches[matches.match_id.isin(set(bt.match_id))]) if not bt.empty else pd.DataFrame()
    allp = pd.concat([bt, mkp]) if not bt.empty else bt
    sc = evaluate.score(allp, matches, markets=("1X2", "OU25", "BTTS")) if not bt.empty else pd.DataFrame()
    cal = evaluate.calibration(bt, matches) if not bt.empty else pd.DataFrame(columns=["pred", "real", "n"])
    sim = engine.simulate_season()
    bt_picks = db.query("SELECT * FROM picks WHERE kind='backtest'")
    bt_sum = recap.summarize(bt_picks) if not bt_picks.empty else pd.DataFrame()
    live_picks = recap.valid_live_picks(matches)
    live_sum = recap.summarize(live_picks) if not live_picks.empty else pd.DataFrame()
    since = pd.Timestamp.today().normalize() - pd.Timedelta(days=8)
    lv = db.query("SELECT match_id, created_at FROM catalog WHERE kind='live' AND result IS NOT NULL "
                  "GROUP BY match_id, created_at")
    ids = recap.pre_kickoff(lv, matches).match_id if not lv.empty else []
    recent = matches[matches.match_id.isin(set(ids)) & (matches.date >= since)].sort_values("date")
    det = recap.match_recap(list(recent.match_id), matches)
    hist = engine.settled_history()
    groups = recap.group_performance(hist) if not hist.empty else pd.DataFrame()
    drift = recap.drift_markets(hist, min_n=300) if not hist.empty else pd.DataFrame()
    played = matches[matches.played]
    target = res["target"]
    md = int(target.matchday.min()) if len(target) and target.matchday.notna().any() else int(played.matchday.max())
    _cat = res["catalog"][res["catalog"].market != "_PARAM"]
    n_sel = int(_cat[_cat.match_id.isin(target.match_id)].groupby("match_id").size().median()) if len(_cat) else 0
    seg = bt_sum[bt_sum.tipo == "seguro"] if not bt_sum.empty else pd.DataFrame()
    seg_txt = (f"{pct(seg.acierto.iloc[0], 1)}" if len(seg) else "–")
    seg_exp = (f"{pct(seg.esperado.iloc[0], 1)}" if len(seg) else "–")
    stale = (f"<span class='chip warn'>{res['stale_count']} sin resultado aún</span>" if res["stale_count"] else "")
    JD.clear()
    CRON_NEEDED.clear()
    RES_REF['res'] = res
    list_html, details_html = match_views(res)
    try:
        played_list, played_details = played_views(matches, res)
    except Exception as ex:
        print(f"[aviso] vista de jugados: {ex}")
        played_list, played_details = "", ""
    details_html += played_details + '<section class="detail" id="archivo-ver" hidden></section>'
    equipos_view = ""
    from . import navegacion as _nav
    tu_franja = tu_linea = ""
    _jornadas_ok = False
    try:   # fichas cortas de lo jugado y fichas de lo que falta: antes que las de equipo, jugador y entrenador, para que
        # sus partidos lleven a la ficha corta y no al archivo (que enseña la simulación y nuestros recuentos)
        fill_played_jornadas(matches)
        fill_future_jornadas(matches)
        _jornadas_ok = True
    except Exception as ex:
        print(f"[aviso] jornadas: {ex}")
    try:   # ficha de cada equipo
        import re as _re
        from . import equipos as _eq
        ids_ = set(_re.findall(r'id="(p-[^"]+)"', details_html + "\n".join(ARCH_FICHAS) + "\n".join(FUT_FICHAS)))
        equipos_view, eq_pages = _eq.build(matches, ids_)
        try:   # «Sigue a tu equipo» (18A)
            tu_franja, tu_linea = _nav.build(matches, ids_)
        except Exception as ex:
            print(f"[aviso] franja de tu equipo: {ex}")
        details_html += eq_pages + '<section class="detail" id="jugador-ver" hidden></section>'
        try:   # «Cómo puede acabar la liga» en su página, con la evolución jornada a jornada (c6, 18/12/2026)
            from . import evolucion as _evo
            _cpa = _evo.page_html(matches, sim, cpl_html(sim))
            if _cpa:
                details_html += _cpa
                CPA_IDS.add("como-acaba")
        except Exception as ex:
            print(f"[aviso] evolución de la liga: {ex}")
        try:   # ficha de cada árbitro (c5)
            details_html += _arb.build(matches, ids_)
        except Exception as ex:
            print(f"[aviso] fichas de árbitro: {ex}")
        n_j = jugadores.build("Segunda" if config.SEGUNDA else "Primera", config.REPORTS_DIR, ids_)
        print(f"Fichas de jugador: {n_j}")
    except Exception as ex:
        print(f"[aviso] fichas de equipo: {ex}")
    _R = None
    _QI = quiniela_interno_html()
    try:   # navegador de jornadas, análisis de cada jornada y balance acumulado
        from . import jornadas as _jor
        _R = _jor.records(matches, res.get("autopsy"))
        if not _jornadas_ok:
            raise RuntimeError("no se pudieron montar las jornadas")
        details_html += "\n".join(ARCH_FICHAS)
        details_html += "\n".join(FUT_FICHAS)
        jnav_html, bal_html = jornadas_html(_R)
    except Exception as ex:
        print(f"[aviso] jornadas: {ex}")
        jnav_html, bal_html = "", ""
    try:   # archivo de la temporada en curso (el resto se genera con `python -m futbol archivo`)
        from . import archive
        cur = matches[matches.played].season.max()
        archive.build([cur], verbose=False)
    except Exception as ex:
        print(f"[aviso] archivo no actualizado: {ex}")
    switch = league_switch(config.LIGA)
    from .equipos import CSS as _eq_css
    from .mapa_tiros import CSS as _mt_css, JS as _mt_js   # el mapa de tiros C (17/12/2026)
    from .equipos_cifras import CSS as _ec_css, JS as _ec_js   # «Equipos en cifras» (20/12/2026)
    # cabeceras de las pestañas
    LC = liga_cifras(matches)
    liga_n = "Segunda División" if config.SEGUNDA else "Primera División"
    temp_n = f"{liga_n} · {matches[matches.played].season.max()}"
    c_j = []
    if LC.get("lider"):
        from .crests import tslug as _ts   # el líder se pulsa y abre su ficha, como el goleador (13/12/2026)
        c_j.append((f"{LC['lider'][1]}<small>pts</small>", f"{LC['lider'][0]}, líder",
                    f"<a class='vst-a' href='#{_ts(LC['lider'][0])}'>{e(nombres.corto(LC['lider'][0]))}</a>, líder"))
    if LC.get("pichichi"):
        _pi = LC["pichichi"]
        _em = LC.get("pichichi_emp", 0)   # 14/12/2026: con cuatro empatados a 9 no se puede decir «máximo goleador» de uno solo
        _cola = "máximo goleador" if not _em else ("empatado arriba con otro" if _em == 1 else f"empatado arriba con {_em} más")
        _cola_h = e(_cola)
        if _em == 1 and LC.get("pichichi_con"):     # 21/12/2026: dice con quién (con varios, cuántos, como en Primera)
            _c0 = LC["pichichi_con"][0]
            _cola = f"empatado arriba con {_c0[0]}"
            _cola_h = f"empatado arriba con <a class='pl vst-a' href='#j/{_c0[1]}'>{e(_c0[0])}</a>"
        elif 2 <= _em <= 4:
            _cola = _cola_h = f"empatado arriba con otros {('dos', 'tres', 'cuatro')[_em - 2]}"
        c_j.append((f"{_pi[1]}<small>goles</small>", f"{_pi[0]}, {_cola}",
                    f"<a class='pl vst-a' href='#j/{_pi[2]}'>{e(_pi[0])}</a>, {_cola_h}" if len(_pi) > 2 else e(f"{_pi[0]}, {_cola}")))
    if LC.get("total"):
        c_j.append((f"{LC['jugados']}<small>/{LC['total']}</small>", "partidos jugados"))
    jn = jnav_html.split("<!--JBLOCKS-->")[0] if "<!--JBLOCKS-->" in jnav_html else ""
    st_jornada = vstage(temp_n, f"Jornada <b>{md}</b>", c_j, extra=jn, tid="jtitle", cls="vst-jor")
    try:
        cur_md = jornada_actual()
    except Exception:
        cur_md = md
    _md_hoy = target.match_id.map(dict(zip(matches.match_id, pd.to_numeric(matches.matchday, errors="coerce")))).fillna(
        pd.to_numeric(target.matchday, errors="coerce"))   # la jornada de hoy (en Segunda se reestima al ingerir)
    _npj = int((_md_hoy == cur_md).sum()); _pp = "partido por jugar" if _npj == 1 else "partidos por jugar"
    c_a = [(str(_npj), f"{_pp} en la jornada {int(cur_md)}" if cur_md == cur_md and cur_md is not None
            else f"{_pp} en la jornada")]   # 13/12/2026: dice cuál, para que no choque al elegir otra en el selector
    if not _sin_mercados():      # sin «Todos los mercados» en las fichas, la cifra prometía algo que no se ve
        c_a.append((str(n_sel), "mercados en cada partido"))
    _ap_html = apuestas_html(res)      # 21/12/2026: el selector de jornada va en la franja de arriba, como en Jornada
    _ap_nav, _ap_cuerpo = _ap_html.split("<!--ABLOCKS-->", 1) if "<!--ABLOCKS-->" in _ap_html else ("", _ap_html)
    st_apuestas = vstage(temp_n, "Las <b>apuestas</b>", c_a, extra=_ap_nav, cls="vst-ap" if _ap_nav else "")
    c_t = []
    _pv = lambda v: ("&gt;99" if v >= 0.995 else f"{100 * v:.0f}") + "<small>%</small>"   # nunca un 100 % que no es seguro
    if sim is not None and not sim.empty:
        S_ = sim.sort_values("campeon", ascending=False)
        c_t.append((_pv(S_.campeon.iloc[0]), f"{nombres.oficial(S_.equipo.iloc[0])}, campeón"))
        if S_.campeon.iloc[1] >= 0.005:
            c_t.append((_pv(S_.campeon.iloc[1]), f"{nombres.oficial(S_.equipo.iloc[1])}, campeón"))
        D_ = sim.sort_values("descenso", ascending=False)
        c_t.append((_pv(D_.descenso.iloc[0]), f"{nombres.oficial(D_.equipo.iloc[0])}, descenso"))
    st_temporada = vstage(temp_n, "La <b>temporada</b>", c_t)
    st_est = vstage(temp_n, "Las <b>estadísticas</b>", est_cifras(matches), wide=True)
    c_e = [(str(LC.get("equipos", "")), "equipos en la liga")]
    if LC.get("usados"):
        c_e.append((str(LC["usados"]), "jugadores han jugado esta temporada"))
    if LC.get("ataque"):
        c_e.append((f"{LC['ataque'][1]}<small>goles</small>", f"{nombres.oficial(LC['ataque'][0])}, mejor ataque"))
    st_equipos = vstage(temp_n, "Los <b>equipos</b>", c_e)
    from . import banderas as _bd_mod
    _bd_css = _bd_mod.css()      # banderas SVG de los países que salen en este panel (19/12/2026)
    _lado_j = standings_html(matches) + leaders_html(matches)
    page = f"""<meta charset="utf-8"><title>{'Segunda' if config.SEGUNDA else 'Primera'} · Al Segundo Palo</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Roboto+Condensed:wght@500;700&display=swap">
<style>{_bd_css}{CSS}{_arb.CSS}{_ej.CSS}{_je.CSS}{_pn.CSS}{_qt.CSS}{_evo_css()}{_eq_css}{_nav.CSS}{_nav.CSS_PILDORA}{_tx.CSS}{_mt_css}{_ec_css}{_fx.CSS}{_fx.COL_CSS}{_fx.DEST_CSS}{_mkui.CSS}{_pq.CSS_PORQUE}{_cj.CSS}
.stand td.tn a {{ display: inline-flex; gap: 6px; align-items: center; color: inherit; text-decoration: none; }} .stand td.tn a:hover span {{ text-decoration: underline; }}
.fh-n {{ color: inherit; text-decoration: none; }}</style>
{appbar_html("2" if config.SEGUNDA else "1", '<a href="#v-jornada" data-view="jornada">Jornada</a><a href="#v-apuestas" data-view="apuestas">Apuestas</a>' + '<a href="#v-temporada" data-view="temporada">Temporada</a><a href="#v-estadisticas" data-view="estadisticas">Estadísticas</a><a href="#v-equipos" data-view="equipos">Equipos</a>' + '<!--INT--><a href="#v-interno" data-view="interno" class="tab-int">Interno</a><!--/INT-->', buscar=True)}
<div class="wrap" id="contenido" role="main" tabindex="-1">
<div id="inicio">
{tu_franja}

<div class="view" data-view="jornada">
  {st_jornada}
  <div class="jgrid"><div class="jmain">
  <section id="jornadas">{jnav_html.split("<!--JBLOCKS-->")[-1]}</section>
  </div>
  <aside class="jside">{_lado_j}</aside></div><style>{columnas.CSS}</style><script>{columnas.JS}</script>
</div>

<div class="view" data-view="apuestas" hidden>
  {st_apuestas}
  {_ap_cuerpo}
</div>



<div class="view" data-view="temporada" hidden>
  {st_temporada}
  {temporada_html(matches, sim)}
</div>

<div class="view" data-view="estadisticas" hidden>
  {st_est}
  {estadisticas_html(matches)}
</div>

<div class="view" data-view="equipos" hidden>
  {st_equipos}
  {tu_linea}{equipos_view}{_tx.mapa_html(matches)}
</div>

{f"""<!--INT--><div class="view" data-view="interno" hidden>
  <div class="jh"><h1>Interno</h1></div>
  <p class="note int-note">Solo para nosotros: resultados, lectura, porcentajes, pruebas con temporadas pasadas y el archivo. No sale en la versión pública.</p>
  <nav class="int-nav" aria-label="Apartados internos"><a href="#int-resultados">Resultados</a><a href="#int-combinadas">Combinadas</a><a href="#int-lectura">¿Leemos bien los partidos?</a><a href="#porcentajes">¿Y los porcentajes?</a>{'<a href="#int-quiniela">Quiniela</a>' if _QI else ''}<a href="#int-historico">Temporadas pasadas</a><a href="#int-archivo">Archivo</a></nav>
  <div class="jh jh2" id="int-resultados"><h1>Resultados</h1></div>
  {resultados_html(_R, res.get("autopsy"), det)}
  <div class="jh jh2" id="int-lectura"><h1>¿Leemos bien los partidos?</h1></div>
  {lectura_temporada_html()}
  <div class="jh jh2" id="porcentajes"><h1>¿Y los porcentajes?</h1></div>
  {modelo_html(groups, cal, allp, matches, bt)}
  {('<div class="jh jh2" id="int-quiniela"><h1>Nuestra quiniela</h1></div>' + _QI) if _QI else ''}
  <div class="jh jh2" id="int-historico"><h1>Temporadas pasadas</h1></div>
  {historico_html()}
  <div class="jh jh2" id="int-archivo"><h1>Archivo desde {config.FIRST_BACKTEST_SEASON}-{(config.FIRST_BACKTEST_SEASON + 1) % 100:02d}</h1></div>
  <section id="archivo-sec">
    <p class="note">Cualquier partido: cómo esperábamos que fuera, cómo fue y cada pronóstico con acierto o fallo.
    Los anteriores a la era en vivo son simulaciones con la información previa a cada partido.</p>
    <div class="arch-ctl">
      <input type="search" id="arch-q" placeholder="Equipo, «barça madrid», «2024-05»…" aria-label="Buscar partido" autocomplete="off">
      <select id="arch-season" aria-label="Temporada"><option value="">Todas las temporadas</option></select>
    </div>
    <div id="arch-list" class="mlist"></div>
  </section>
</div><!--/INT-->"""}


</div>
{details_html}
{"".join(old_match_html(x) for x in sorted(CRON_NEEDED))}
{site_footer("Fuentes: football-data.co.uk (resultados, estadísticas y cuotas de referencia) y openfootball (calendario). Goles esperados: cálculo propio con la narración de ESPN. "
              "Jugadores, onces y estilos: ESPN. Biografías y trayectorias: Wikidata (CC0) y ESPN. Caras de los jugadores: Wikimedia Commons (autor y licencia en cada foto). Árbitros: BDFutbol y designaciones publicadas. Clima: Open-Meteo. "
              "Noticias: Marca, AS, Mundo Deportivo, Relevo y ESPN. Resúmenes en vídeo: canales oficiales de LaLiga en YouTube.")}
</div>
""" + clasif_data_js() + JORNADAS_JS + "<!--INT--><script>window.LAB_INTERNO = true;</script><!--/INT-->" + ARCHIVE_JS + f"<script>window.LAB_TEMPORADA = {json.dumps(str(matches[matches.played].season.max()))}; window.LAB_URL = {_web.lab_url_js(config.LIGA)};</script>" + DATOS_JS + "<!--LAB_BUSCA-->" + jugadores.VISOR_JS + _fx.JS + _mt_js + _ec_js + _fx.COL_JS + _fx.DEST_JS + _fx.EQ_JS + _mkui.JS + _qt.JS + BUSCA_JS + _evo_js() + JS.replace("__LIGA__", config.LIGA) + _tx.JS + _nav.JS + _nav.pildora_html() + _nav.JS_PILDORA + """
"""
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    try:   # los onces dibujados de las fichas cortas, aparte (se cargan al abrir una)
        _od = config.REPORTS_DIR / "onces"
        _od.mkdir(parents=True, exist_ok=True)
        _ss = str(matches[matches.played].season.max())
        (_od / f"{_ss}.json").write_text(con_acentos(json.dumps(ONCES_LAZY, ensure_ascii=False, separators=(",", ":"))), encoding="utf-8")
    except Exception as ex:
        print(f"[aviso] onces de las fichas cortas: {ex}")
    try:   # los tiros del mapa C, aparte (se descargan cuando el mapa entra en pantalla)
        from . import mapa_tiros as _mt
        _mt.escribir(str(matches[matches.played].season.max()), locals().get("ids_"))
    except Exception as ex:
        print(f"[aviso] tiros del mapa: {ex}")
    path = config.REPORTS_DIR / "panel.html"
    from . import crests as _cr
    page = page.replace("<!--LAB_BUSCA-->", busca_data_js(matches, page))   # al final: necesita saber qué fichas hay en la página
    from . import tema
    page = tema.aplicar(_cr.with_crests(es_texto(es_decimals(page))))   # barra y cabeceras de marca, lectura sobre claro
    page = con_acentos(page)                                               # «Álvaro Marín» en todas partes, no «Alvaro Marin»
    page = page.replace("En cada partido, <b>La recomendada</b>", "En cada partido, <b>la recomendada</b>")   # 13/12/2026: en las fichas de Segunda salía con mayúscula
    completo = page.replace("<!--INT-->", "").replace("<!--/INT-->", "")
    final = diferido.diferir if FICHAS_DIFERIDAS else (lambda h: h)   # lo último: fichas y jornadas ocultas, como texto
    if PANEL_UNICO and not config.WEB:   # modo web (LAB_WEB=1): siempre la pública y la interna por separado
        path.write_text(final(completo), encoding="utf-8")
    else:
        # Dos salidas del mismo panel: la pública, sin la pestaña Interno ni recuentos nuestros (lo que va entre las
        # marcas INT), y la completa, que solo se publica en la página privada del dueño (6/12/2026).
        path.write_text(final(_re_int.sub("", page)), encoding="utf-8")
        interno = config.REPORTS_DIR / "interno"
        interno.mkdir(parents=True, exist_ok=True)
        liga_ = "Segunda" if config.SEGUNDA else "Primera"
        completo = completo.replace(f"<title>{liga_} · Al Segundo Palo</title>", f"<title>Interno {liga_}</title>", 1)
        if config.WEB:   # en la web, lo que se guardaba con claude.use va al almacén propio (futbol/web_api.py)
            completo = _web.con_shim(completo, config.LIGA)
        else:   # la página «Interno» (artifact privado): Primera en la raíz y Segunda en segunda/; abre en Interno
            sel = ("<nav class='int-liga' aria-label='Liga'>"
                   + ("<a href='../index.html#v-interno'>Primera</a><b>Segunda</b>" if config.SEGUNDA else "<b>Primera</b><a href='segunda/panel.html#v-interno'>Segunda</a>")
                   + "</nav><style>.int-liga{display:flex;gap:6px;margin:0 0 14px}.int-liga>*{font:700 12px/1 var(--etiqueta,'Roboto Condensed',sans-serif);"
                   "letter-spacing:.08em;text-transform:uppercase;padding:10px 14px;border-radius:4px;min-height:44px;box-sizing:border-box;display:inline-flex;align-items:center}"
                   ".int-liga b{background:var(--marino,#13294b);color:#fff}.int-liga a{background:#fff;color:var(--marino,#13294b);box-shadow:0 1px 3px rgba(0,0,0,.12);text-decoration:none}"
                   ".int-liga a:hover{background:#eef2f7}</style>")
            completo = completo.replace('<div class="jh"><h1>Interno</h1></div>', '<div class="jh"><h1>Interno</h1></div>' + sel, 1)
            completo = completo.replace("</title>", "</title><script>if(!location.hash||location.hash=='#')location.replace('#v-interno');</script>", 1)
        (interno / "panel.html").write_text(final(completo), encoding="utf-8")
    from . import fotos
    fotos.copy_to(config.REPORTS_DIR)
    return str(path)


# ----------------------------------------------------------------------------
# Ficha de partido: análisis, campo, duelos, estilos, jugadores
# ----------------------------------------------------------------------------
POS_XY = {"G": (5, 50), "SW": (14, 50), "CD": (18, 50), "CD-L": (19, 64), "CD-R": (19, 36), "LB": (24, 86),
          "RB": (24, 14), "LWB": (30, 88), "RWB": (30, 12), "DM": (31, 50), "CM": (40, 50), "CM-L": (40, 66),
          "CM-R": (40, 34), "M": (40, 50), "LM": (45, 85), "RM": (45, 15), "AM": (52, 50), "AM-L": (55, 78),
          "AM-R": (55, 22), "LF": (60, 74), "RF": (60, 26), "LW": (60, 84), "RW": (60, 16), "CF-L": (63, 60),
          "CF-R": (63, 40), "RCF": (63, 42), "LCF": (63, 58), "F": (66, 50), "ST": (66, 50)}



def _sin_modelo(t: str) -> str:
    """Previas selladas antiguas que dicen «el modelo da un 58 % a la Real, un 23 % al empate…» (21/12/2026, revisión): en lo
    público no hay «el modelo» ni porcentajes del 1 X 2 en el texto. Solo cómo se enseña, el texto sellado no se toca: la frase
    con el reparto del 1 X 2 se quita y en las demás «el modelo» se dice en primera persona o como «nuestro cálculo»."""
    import re as _re
    out = []
    for ln in t.split("\n"):
        if _re.search(r"\bmodelo\b", ln, _re.I):
            fr = _re.split(r"(?<=[.!?])\s+", ln)
            # las frases con el reparto del 1 X 2 («un 23 % al empate», «a la victoria local») salen
            fr = [x for x in fr if not (_re.search(r"\bmodelo\b", x, _re.I) and _re.search(
                r"%\s+(?:al|del|para el|a la|de la)\s+(?:empate|victoria)|%\s+(?:a|para)\s+(?:la\s+)?victoria|reparte el partido|\bX\b"
                r"|opciones de ganar|%\s+de\s+(?:opciones|victoria)|apartarse de", x, _re.I))]
            ln = " ".join(fr)
            if not ln.strip() or _re.fullmatch(r"[-\s*]*", ln):
                continue
            for a, b in ((r"\b([Ee])l modelo da\b", lambda m: "Damos" if m.group(1) == "E" else "damos"),
                         (r"\b([Ee])l modelo espera\b", lambda m: "Esperamos" if m.group(1) == "E" else "esperamos"),
                         (r"\b([Ee])l modelo ve\b", lambda m: "Vemos" if m.group(1) == "E" else "vemos"),
                         (r"\b([Ee])l modelo le baja\b", lambda m: "Le bajamos" if m.group(1) == "E" else "le bajamos"),
                         (r"\b([Ee])l modelo baja\b", lambda m: "Bajamos" if m.group(1) == "E" else "bajamos"),
                         (r"\b([Ee])l modelo sube\b", lambda m: "Subimos" if m.group(1) == "E" else "subimos"),
                         (r"\bMercado y modelo\b", lambda m: "Mercado y nuestras cifras"),
                         (r"\bModelo y mercado\b", lambda m: "Nuestras cifras y el mercado"),
                         (r"\bModelo con el once\b", lambda m: "Nuestras cifras con el once"),
                         (r"\b([Ee])l modelo\b", lambda m: "Nuestro cálculo" if m.group(1) == "E" else "nuestro cálculo"),
                         (r"\b([Dd])el modelo\b", lambda m: m.group(1) + "e nuestro cálculo"),
                         (r"\b([Aa])l modelo\b", lambda m: m.group(1) + " nuestro cálculo")):
                ln = _re.sub(a, b, ln)
        out.append(ln)
    return "\n".join(out)


def _texto_publico(t: str) -> str:
    """Lo que se publica de una previa sellada no habla de simulaciones («menos IA en las frases», 12/12/2026): «en el
    29 % de las simulaciones» se lee «en el 29 % de los casos». El texto sellado no se toca; solo cómo se enseña."""
    import re as _re
    if isinstance(t, str) and _re.search(r"\bmodelo\b", t, _re.I):
        t = _sin_modelo(t)
    if not isinstance(t, str) or "simulaci" not in t:
        return t
    t = _re.sub(r"\b([Dd]e cada \w+) simulaciones\b", r"\1 veces", t)
    t = _re.sub(r"\b([Ll])as simulaciones\b", lambda m_: ("L" if m_.group(1) == "L" else "l") + "os casos", t)
    return _re.sub(r"\bsimulaciones\b", "casos", t)


def _doc_publico(d):
    if not isinstance(d, dict):
        return d
    d = dict(d)
    d["previa"] = _texto_publico(d.get("previa", ""))
    if isinstance(d.get("tesis"), list):
        d["tesis"] = [dict(x, texto=_texto_publico(x.get("texto", ""))) if isinstance(x, dict) else x for x in d["tesis"]]
    return d

def _re_bold(t: str) -> str:
    """**negrita** → <b> (sobre texto ya escapado); quita los asteriscos sueltos."""
    import re as _re
    return _re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t).replace("**", "")


def _md(text: str, equipos=None) -> str:
    """Markdown mínimo (títulos, listas, negritas) a HTML seguro. Con `equipos`, los nombres de sus jugadores y entrenadores
    se enlazan a su ficha al pintar (el texto no cambia)."""
    import re as _re
    out, in_list = [], False
    for raw in (text or "").splitlines():
        if equipos:
            try:
                line = _enlaza_nombres(raw.strip(), equipos)
            except Exception:
                line = e(raw.strip())
        else:
            line = e(raw.strip())
        line = _re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", line)
        if not line:
            if in_list:
                out.append("</ul>"); in_list = False
            continue
        if line.startswith("## "):
            if in_list:
                out.append("</ul>"); in_list = False
            out.append(f"<h4 class='an-h'>{line[3:]}</h4>")
        elif _re.match(r"^(\d+\.|-) ", line):
            if not in_list:
                out.append("<ul class='an-ul'>"); in_list = True
            out.append(f"<li>{_re.sub(r'^(\d+\.|-) ', '', line)}</li>")
        else:
            if in_list:
                out.append("</ul>"); in_list = False
            out.append(f"<p class='an-p'>{line}</p>")
    if in_list:
        out.append("</ul>")
    return "".join(out)


DEPTH = {"G": 0, "SW": 1, "CD": 1, "CD-L": 1, "CD-R": 1, "LB": 1, "RB": 1, "D": 1, "LWB": 1.4, "RWB": 1.4,
         "DM": 2, "CM": 2.5, "CM-L": 2.5, "CM-R": 2.5, "M": 2.5, "LM": 2.6, "RM": 2.6, "AM": 3, "AM-L": 3.2,
         "AM-R": 3.2, "LW": 3.6, "RW": 3.6, "LF": 3.8, "RF": 3.8, "CF-L": 4, "CF-R": 4, "LCF": 4, "RCF": 4,
         "F": 4, "ST": 4}


def _lat(pos) -> float:
    a = (pos or "").upper() if isinstance(pos, str) else ""
    if a.endswith("-L") or a in ("LB", "LWB", "LM", "LW", "LF", "LCF"):
        return 0.0
    if a.endswith("-R") or a in ("RB", "RWB", "RM", "RW", "RF", "RCF"):
        return 2.0
    return 1.0


def _lines(players: list, formation) -> list[list]:
    """Agrupa el once en líneas (portero, defensa, medios, ataque) según el sistema."""
    gk = [p for p in players if (p[1] or "") == "G"][:1]
    rest = sorted([p for p in players if p not in gk], key=lambda p: (DEPTH.get(p[1] or "", 2.5), _lat(p[1])))
    counts = None
    if isinstance(formation, str):
        try:
            counts = [int(x) for x in formation.split("-")]
        except ValueError:
            counts = None
    if not counts or sum(counts) != len(rest):
        groups = {}
        for p in rest:
            d = DEPTH.get(p[1] or "", 2.5)
            k = 1 if d < 1.5 else 2 if d < 2.8 else 3 if d < 3.5 else 4
            groups.setdefault(k, []).append(p)
        lines = [groups[k] for k in sorted(groups)]
    else:
        lines, i = [], 0
        for n in counts:
            lines.append(rest[i:i + n]); i += n
    return [gk] + [sorted(l, key=lambda p: _lat(p[1])) for l in lines if l]


def pitch_svg(an, xi: dict, home: str, away: str, formation: dict | None = None, tag: str = "", inc: dict | None = None) -> str:
    """Pizarra vertical: local abajo atacando hacia arriba, visitante arriba atacando hacia abajo."""
    W, H = 420, 670
    m = 14
    top, bot = 26, H - 26          # el campo va de `top` a `bot`; los rótulos fuera
    PH = bot - top
    parts = [f"<svg viewBox='0 0 {W} {H}' width='100%' class='pitch' role='img' aria-label='Alineaciones de {e(home)} y {e(away)}'>",
             f"<rect x='{m}' y='{top}' width='{W - 2 * m}' height='{PH}' rx='8' fill='var(--pitch)' stroke='var(--pitch-line)'/>",
             f"<line x1='{m}' y1='{H / 2}' x2='{W - m}' y2='{H / 2}' stroke='var(--pitch-line)'/>",
             f"<circle cx='{W / 2}' cy='{H / 2}' r='46' fill='none' stroke='var(--pitch-line)'/>",
             f"<rect x='{W / 2 - 90}' y='{top}' width='180' height='70' fill='none' stroke='var(--pitch-line)'/>",
             f"<rect x='{W / 2 - 90}' y='{bot - 70}' width='180' height='70' fill='none' stroke='var(--pitch-line)'/>",
             f"<rect x='{W / 2 - 40}' y='{top}' width='80' height='26' fill='none' stroke='var(--pitch-line)'/>",
             f"<rect x='{W / 2 - 40}' y='{bot - 26}' width='80' height='26' fill='none' stroke='var(--pitch-line)'/>"]
    formation = formation or {}
    from . import crests
    kh, ka = crests.kits_for(home, away)
    import re as _re
    uid = _re.sub(r'[^a-z0-9]', '', (home + away).lower()) + tag
    defs = []
    for sd, (base, sec, pat) in (("home", kh), ("away", ka)):
        if pat == "rayas":
            inner = f"<rect width='1' height='1' fill='{base}'/>" + "".join(f"<rect x='{x:.3f}' width='0.125' height='1' fill='{sec}'/>" for x in (0.125, 0.375, 0.625, 0.875))
        elif pat == "franja":
            inner = f"<rect width='1' height='1' fill='{base}'/><rect y='0.36' width='1' height='0.22' fill='{sec}'/>"
        elif pat == "banda":
            inner = f"<rect width='1' height='1' fill='{base}'/><polygon points='0.05,0 0.35,0 1,0.75 1,1 0.85,1' fill='{sec}'/>"
        else:
            inner = f"<rect width='1' height='1' fill='{base}'/>"
        defs.append(f"<pattern id='kit-{sd}-{uid}' patternContentUnits='objectBoundingBox' width='1' height='1'>{inner}</pattern>")
    parts.append("<defs>" + "".join(defs) + "</defs>")
    shirt = "M-7,-10 L-3,-11 Q0,-8 3,-11 L7,-10 L12,-4 L8.5,-1 L7,-3 L7,11 L-7,11 L-7,-3 L-8.5,-1 L-12,-4 Z"
    etq = lu_etiquetas([(an.name.get(pid, str(pid)) if an is not None else str(pid)) for sd in ("home", "away") for pid, _ in xi.get(sd, [])])
    trim = {"home": kh, "away": ka}
    gk = dict(zip(("home", "away"), _gk_colors(kh, ka)))
    for sd, color, team in (("home", trim["home"][1] if trim["home"][0].lower() in ("#ffffff",) else trim["home"][0], home),
                            ("away", trim["away"][1] if trim["away"][0].lower() in ("#ffffff",) else trim["away"][0], away)):
        lines = _lines(xi.get(sd, []), formation.get(sd))
        n_lines = len(lines)
        for li, line in enumerate(lines):
            # profundidad: portero junto a su portería, la línea más adelantada cerca del centro
            depth = 0.06 + 0.40 * (li / max(n_lines - 1, 1))
            y = top + PH * (1 - depth) if sd == "home" else top + PH * depth
            fila = []
            for k, (pid, pos) in enumerate(line):
                frac = (k + 1) / (len(line) + 1)
                x = m + (W - 2 * m) * (frac if sd == "home" else 1 - frac)
                name = an.name.get(pid, str(pid)) if an is not None else str(pid)
                short = etq.get(name, name)   # 20/12/2026: el mismo nombre corto que el once del Resumen («Vinícius», «Güler», «Sučić»)
                fila.append({"pid": pid, "pos": pos, "x": x, "name": name, "short": short, "dy": 25})
            # en el móvil los nombres de una misma línea tampoco se pisan: primero el apellido y, si aún chocan, uno baja
            fila.sort(key=lambda q: q["x"])
            for a, b in zip(fila, fila[1:]):
                w_ = lambda q: len(q["short"]) * 7.6      # los nombres reales miden de 6,3 a 8,6 por letra a 13 px («Hernández» y «Marc Casadó» se tocaban)
                if b["x"] - a["x"] < (w_(a) + w_(b)) / 2 + 10:
                    for q in (a, b):
                        ps = q["name"].split()
                        if len(ps) >= 2 and q["short"] == q["name"]:
                            q["short"] = ps[-1] if ps[-2].lower() not in _PARTICULAS else " ".join(ps[-2:])
                    if b["x"] - a["x"] < (w_(a) + w_(b)) / 2 + 10 and a["dy"] == 25:
                        b["dy"] = 39
            for q in fila:
                pid, pos, x, name, short = q["pid"], q["pos"], q["x"], q["name"], q["short"]
                parts.append(f"<a href='#j/{_pid(pid)}' class='lu-a'><g><title>{e(name)}{' · ' + jugadores.POS[pos] if jugadores.POS.get(pos) else ''}{e(lu_titulo(name, inc, sd))} · ver su ficha</title>"
                             f"<path d='{shirt}' transform='translate({x:.0f} {y:.0f})' fill='{gk[sd] if (pos or '') == 'G' else f'url(#kit-{sd}-{uid})'}' stroke='rgba(0,0,0,.45)' stroke-width='1'/>{lu_marcas(name, x, y, inc, 1.0, sd)}"
                             f"<text x='{x:.0f}' y='{y + q['dy']:.0f}' text-anchor='middle' class='pl'>{e(short)}</text></g></a>")
        fm = formation.get(sd) or "–"
        ty = H - 7 if sd == "home" else 17
        parts.append(f"<text x='{m + 4}' y='{ty}' class='pf' fill='{color}'>{e(team)} · {e(str(fm))}</text>")
    parts.append("</svg>")
    return "".join(parts)


STYLE_ROWS = [("possessionPct", "Posesión %", "{:.0f}"), ("totalPasses", "Pases", "{:.0f}"), ("pass_acc", "Precisión", "{:.0%}"),
              ("totalCrosses", "Centros", "{:.1f}"), ("long_share", "Juego directo", "{:.0%}"), ("totalTackles", "Entradas", "{:.1f}"),
              ("totalClearance", "Despejes", "{:.1f}"), ("foulsCommitted", "Faltas", "{:.1f}")]


def style_html(an, home: str, away: str) -> str:
    if an is None or not an.style_for.get(home) or not an.style_for.get(away):
        return "<p class='note'>Sin datos de estilo suficientes.</p>"
    rows = []
    for k, lab, fmt in STYLE_ROWS:
        if k in getattr(an, "sin_dato", set()):   # ESPN no lo da esta temporada (Segunda: centros, balón largo)
            continue
        a, b = an.style_for[home].get(k), an.style_for[away].get(k)
        lg = [v.get(k) for v in an.style_for.values() if v.get(k) is not None]
        if a is None or b is None or not lg:
            continue
        mx = max(max(lg), a, b) or 1
        rows.append(f"<div class='sty'><span class='sv h'>{fmt.format(a)}</span>"
                    f"<span class='sb'><i class='h' style='width:{100 * a / mx:.0f}%'></i></span>"
                    f"<span class='sl'>{lab}</span>"
                    f"<span class='sb'><i class='a' style='width:{100 * b / mx:.0f}%'></i></span>"
                    f"<span class='sv a'>{fmt.format(b)}</span></div>")
    return f"<div class='stys'><div class='sty head'><span>{e(home)}</span><span></span><span>últimos partidos</span><span></span><span>{e(away)}</span></div>{''.join(rows)}</div>"


def duels_html(an, xi: dict, home: str, away: str) -> str:
    """Duelos por banda: quién ataca, quién defiende y cuántas faltas hacen/reciben, en barras."""
    from . import crests
    if an is None:
        return ""
    items = []
    for d in an.duels(xi)[:4]:
        atk_team = home if d["atacan"] == "home" else away
        def_team = away if d["atacan"] == "home" else home
        lvl = "alto" if d["riesgo_tarjeta"] > 1.5 else "medio" if d["riesgo_tarjeta"] > 0.8 else "bajo"
        bar = lambda v: f"<span class='dl-bar'><i style='width:{min(100, 100 * v / 3):.0f}%'></i></span>"
        num = lambda v: f"{v:.1f}".replace(".", ",")
        atk = "".join(f"<li><span class='dl-n'>{jl(x['jugador'], atk_team)}</span>{bar(x['foulsSuffered'])}<b>{num(x['foulsSuffered'])}</b></li>" for x in d["atacantes"])
        dfn = "".join(f"<li><span class='dl-n'>{jl(x['jugador'], def_team)}<small>{('amarilla cada ' + str(max(1, round(1 / x['yellowCards']))) + ' partidos') if x['yellowCards'] else 'sin amarillas'}</small></span>"
                      f"{bar(x['foulsCommitted'])}<b>{num(x['foulsCommitted'])}</b></li>" for x in d["defensores"])
        items.append(f"""<div class="dl-card"><div class="dl-h">{crests.img(atk_team, 22)}<b>{e(atk_team)}</b><span>ataca por la {'izquierda' if d['banda_ataque'] == 'L' else 'derecha'}</span>
  <em class="dl-r r-{lvl}">Riesgo de tarjeta {lvl}</em></div>
  <div class="dl-b"><div><small>Atacantes · faltas recibidas</small><ul>{atk}</ul></div>
  <div><small>Defensas {e(nombres.del_(def_team))} · faltas cometidas</small><ul>{dfn}</ul></div></div></div>""")
    return "<div class='dl-grid'>" + "".join(items) + "</div><p class='note'>Media de faltas por partido de cada jugador hasta este encuentro.</p>"


def players_html(pt: pd.DataFrame, match_id: str, home: str, away: str, partes: bool = False):
    """Mercados de jugador: un selector por mercado y una lista con barras (probabilidad y cuota mínima). Con `partes`
    (20/12/2026, orden nuevo de la ficha): (la etiqueta y los tres primeros de la primera lista, el selector entero)."""
    from . import crests
    from .player_markets import MARKETS as _PM, NOT_IN_BET365 as _NB
    if pt is None or pt.empty:
        return ""
    g = pt[pt.match_id == match_id]
    from . import fichajes as _fc      # «Marcará» y los demás: sin quien ya no está (22/12/2026)
    g = g[[_fc.sigue_en(home if s_ == "home" else away, n_) for s_, n_ in zip(g.side, g.jugador)]]
    if g.empty:
        return ""
    tabs, panes, tres = [], [], ("", "")
    # 20/12/2026 (C10): lo primero que se ve es «Marcará», el mercado de jugador que más se busca; después el resto
    _orden = sorted((k for k in _PM if k in g), key=lambda k: k != "gol")
    for i, (k, (lab, _, _)) in enumerate((k, _PM[k]) for k in _orden):
        top = g.sort_values(k, ascending=False).head(8)
        rows = "".join(
            f"<li><span class='rk'>{j}</span>{crests.img(home if r.side == 'home' else away, 20)}"
            f"<span class='pm-n'><b>{jl(r.jugador, home if r.side == 'home' else away)}</b><small>{e(home if r.side == 'home' else away)}</small></span>"
            f"<span class='pm-bar'><i style='width:{100 * getattr(r, k):.0f}%'></i></span><b class='pm-p'>{pct(getattr(r, k))}</b>"
            f"<small class='pm-q'>desde {_c(1 / max(getattr(r, k), 1e-6))}</small></li>" for j, r in enumerate(top.itertuples(), 1))
        if i == 0:
            tres = (lab, rows.split("</li>")[:3])
        tabs.append(f"<button type='button' data-k='{k}' aria-pressed='{'true' if i == 0 else 'false'}'>{e(lab)}</button>")
        note = "<p class='note'>Las casas no suelen ofrecer este mercado.</p>" if k in _NB else ""
        panes.append(f"<div class='seg-p' data-k='{k}'{'' if i == 0 else ' hidden'}><ul class='pm-list'>{rows}</ul>{note}</div>")
    full = (f"<div class='seg'><div class='seg-tabs'>{''.join(tabs)}</div>{''.join(panes)}</div>"
            "<p class='note'>Para titulares (once confirmado o probable). Si el jugador no juega, la apuesta se anula. «Desde» es la cuota mínima para que compense.</p>")
    if not partes:
        return full
    lab, lis = tres
    top3 = (f"<div class='pj-top'><div class='pj-lab'>{e(lab)}</div><div class='seg'><div class='seg-p'><ul class='pm-list'>"
            f"{''.join(x + '</li>' for x in lis if x.strip())}</ul></div></div></div>") if lis else ""
    return top3, full


def _re0(v) -> str:
    """«21.0-8.0» → «21-8»: los enteros sin el «,0» de sobra."""
    import re as _re
    return _re.sub(r"(?<![\d.,])(\d+)\.0(?![\d])", r"\1", str(v))


def _nombre_ent(n) -> str:
    """Nombre del entrenador como se le conoce (equipos.nombre_entrenador), no el legal de la base."""
    try:
        from .equipos import nombre_entrenador
        return nombre_entrenador(n)
    except Exception:
        return str(n or "")


def _real_txt(stat, v) -> str:
    """Lo que pasó en una previsión concreta, dicho como se lee (10/12/2026): «57 %» y no «56,90»; «sí» y no «1,0»; «2» y no «2,0»."""
    if v is None or (isinstance(v, float) and v != v):
        return ""
    st = str(stat or "")
    if st == "resultado":
        return {"1": "victoria local", "X": "empate", "2": "victoria visitante"}.get(str(v), str(v))
    try:
        f = float(v)
    except (TypeError, ValueError):
        return str(v)
    if st.startswith(("posesion", "pct_")) or "_pct" in st:
        return f"{f:.0f} %"
    if st in ("ambos_marcan",) or st.startswith(("ambos_", "marcan_")):
        return "sí" if f >= .5 else "no"
    if f == int(f):
        return str(int(f))
    return f"{f:.2f}".replace(".", ",")      # 2.2469304478386793 → 2,25


def _cronica_con_listas(r) -> bool:
    """¿La crónica del partido ya pinta «Se cumplió / No se cumplió»? (entonces «Lo que dijimos» de la previa sobra)."""
    try:
        from . import analyst
        c = analyst.load_cronica(r.match_id)
    except Exception:
        return False
    return bool(c and (c.get("acertamos") or c.get("fallamos")))


def _previa_corta(md: str, equipos=None) -> tuple[str, str]:
    """La previa de un partido jugado partida en (lo que va a la vista, el resto en Markdown): la sección «La lectura en tres
    frases» o, si no la tiene, el primer párrafo del texto. Con nombres pulsables, como «El partido en 30 segundos»."""
    import re as _re
    lines = (md or "").splitlines()
    ini = next((i for i, l in enumerate(lines) if _re.match(r"^##\s+la lectura en tres frases\b", l.strip().lower())), None)
    if ini is not None:
        fin = next((j for j in range(ini + 1, len(lines)) if lines[j].strip().startswith("## ")), len(lines))
        corto = "\n".join(lines[ini + 1:fin]).strip()
        if corto:
            return _md(corto, equipos), "\n".join(lines[:ini] + lines[fin:])
    k = next((i for i, l in enumerate(lines) if l.strip() and not l.strip().startswith(("#", "-", "*")) and not _re.match(r"^\d+\.", l.strip())), None)
    if k is None:
        return "", md or ""
    return _md(lines[k], equipos), "\n".join(lines[:k] + lines[k + 1:])


def _previa_jugada_html(pv, LX: dict, equipos) -> str:
    """El bloque «La previa» de la ficha jugada (20/12/2026, mismo patrón que la ficha sin jugar): la lectura en tres frases a la
    vista y, plegado, «Leer la previa entera» con las piezas de la pestaña Análisis y cada título una sola vez: dónde se decide
    (tarjetas cortas y su texto) → cómo puede ir (ídem) → dónde puede fallar → los dos equipos, momento a momento → «Cómo llegaban»
    (el texto de la actualidad, al final; 21/12/2026).
    Si la previa no trae el texto de una sección, van las tarjetas largas, como en la ficha sin jugar."""
    import re as _re
    corto, resto, tes = pv
    S = _previa_secciones(resto)
    partes, cur = {}, None
    for ln in (S["claves"] or "").splitlines():
        m_ = _re.match(r"^##\s+(.+)$", ln.strip())
        if m_:
            cur = m_.group(1).strip(); partes[cur] = ""
        elif cur is not None:
            partes[cur] += ln + "\n"
        elif ln.strip():
            partes.setdefault("claves", ""); partes["claves"] += ln + "\n"; cur = "claves"
    ini = lambda k, p_: k.lower().startswith(p_)
    t_dec = next((v for k, v in partes.items() if ini(k, "dónde se decide") and v.strip()), "")
    t_ir = next((v for k, v in partes.items() if ini(k, "cómo puede ir") and v.strip()), "")
    otros = "".join(f"## {k}\n{v}\n" if not ini(k, "claves") else f"{v}\n" for k, v in partes.items()
                    if not (ini(k, "dónde se decide") or ini(k, "cómo puede ir")) and v.strip())
    md_ = lambda t: _md(t, equipos)
    sec = lambda tit, body: f"<h4 class='an-h'>{e(tit)}</h4>{body}" if body.strip() else ""
    txt = lambda t: f"<div class='ax-claves' style='margin-top:14px'>{md_(t)}</div>" if t.strip() else ""
    d = ""
    cards = LX.get("cruces_cards_corto" if t_dec else "cruces_cards")
    if cards or t_dec:
        d += sec("Dónde se decide", (f"<div class='cx-grid'>{cards}</div>" if cards else "") + txt(t_dec))
    cards = LX.get("escenarios_cards_corto" if t_ir else "escenarios_cards")
    if cards or t_ir:
        vig = f"<div class='lx-vg'><b>Qué vigilar en directo</b>{LX['vigilar']}</div>" if LX.get("vigilar") else ""
        d += sec("Cómo puede ir", (f"<div class='es-grid'>{cards}</div>{vig}" if cards else "") + txt(t_ir))
    d += sec("Dónde puede fallar", md_(S["fallar"]))
    d += sec("Bajas", md_(S["bajas"]))
    d += md_(otros)
    mo = LX.get("momentos_body")
    d += sec("Los dos equipos, momento a momento", mo or "")
    d += tes
    d += sec("Cómo llegaban", md_(S["plan"]))
    if not (corto.strip() or d.strip()):
        return ""
    return f"<div class='panel lx-prev'><h3>La previa</h3>{corto}{_pleg('Leer la previa entera', d)}</div>"


# 20/12/2026: algunas tesis selladas llevan una nota de proceso («Algo por debajo del modelo porque…», «Un punto menos que la
# cifra del modelo por la Copa…», «va algo por debajo de lo esperado porque…»). La previa sellada no se toca: la nota se quita al
# pintar la tesis en lo público y se deja en Interno (entre las marcas INT).
_TESIS_NOTA_FRASE = re.compile(
    r"(?:(?<=[.!?])\s+)((?:Confianza\s+)?(?:algo|un\s+punto|algo\s+menos\s+de\s+confianza|un\s+punto\s+menos|algo\s+menos|algo\s+m[aá]s|un\s+punto\s+m[aá]s)\b"
    r"[^.]*?\bmodelo\b[^.]*\.?)\s*$", re.I)
_TESIS_NOTA_CLAUSULA = re.compile(r"(?:\s*;\s*|\s+)(va\s+(?:algo\s+|un\s+punto\s+)?por\s+(?:debajo|encima)\s+de\s+lo\s+esperado\s+porque[^.]*)\.?\s*$", re.I)
_TESIS_NOTA_PAREN = re.compile(r"\s*\(((?:algo|un\s+punto)\s+(?:menos|m[aá]s)\s+que\s+el\s+modelo[^)]*)\)\s*\.?\s*$", re.I)


_TESIS_NOTA_ANY = re.compile(r"\bmodelo\b|\bpor\s+(?:debajo|encima)\s+de\s+lo\s+(?:que|esperado)\b", re.I)


def tesis_texto(texto: str) -> tuple[str, str]:
    """(texto público de la tesis, nota de proceso quitada o «»)."""
    t = (texto or "").strip()
    # 21/12/2026: por frases: la primera es la tesis; las siguientes que hablan de la confianza frente al modelo son la nota
    fr = re.split(r"(?<=[.!?])\s+", t)
    if len(fr) > 1:
        notas = [x for x in fr[1:] if _TESIS_NOTA_ANY.search(x)]
        if notas:
            resto = [fr[0]] + [x for x in fr[1:] if x not in notas]
            return " ".join(resto).strip(), " ".join(notas).strip()
    for rx in (_TESIS_NOTA_FRASE, _TESIS_NOTA_CLAUSULA, _TESIS_NOTA_PAREN):
        m = rx.search(t)
        if m:
            nota = m.group(1).strip()
            t = t[:m.start()].rstrip()
            if t and t[-1] not in ".!?":
                t += "."
            return t, nota
    return t, ""


def _tesis_html(texto: str) -> str:
    """La tesis escapada, sin la nota de proceso; la nota queda solo en la versión Interno."""
    t, nota = tesis_texto(texto)
    return e(t) + (f"<!--INT--> <small class='nd'>(Nota: {e(nota)})</small><!--/INT-->" if nota else "")


def analyst_html(doc: dict | None, results: pd.DataFrame | None, equipos=None, sin_tesis: bool = False, partes: bool = False):
    """La previa del analista con «Lo que dijimos» (las tesis con su ✓/✗). `sin_tesis` quita esa lista (la ficha jugada ya la
    tiene en «Se cumplió / No se cumplió»). Con `partes`, devuelve (lo que va a la vista, el resto en Markdown, las tesis) para el bloque «La previa»."""
    if not doc:
        n_ = "<p class='note'>La previa sale la semana del partido.</p>"
        return (n_, "", "") if partes else n_
    res = {}
    if results is not None and not results.empty:
        res = {int(r.n): r for r in results.itertuples()}
    lis = []
    for i, t in enumerate(doc.get("tesis", []), 1):
        r = res.get(i)
        mark = {"acierto": "✓", "fallo": "✗", "anulada": "↺"}.get(getattr(r, "estado", ""), "·")
        cls = {"acierto": "res-win", "fallo": "res-lose"}.get(getattr(r, "estado", ""), "nd")
        rv = _real_txt(getattr(r, "stat", ""), r.real) if r is not None else None
        real = f" <span class='nd'>(real: {e(rv)})</span>" if rv else ""
        lis.append(f"<li><span class='{cls}'>{mark}</span> {_tesis_html(t['texto'])} <span class='nd'>· {pct(t['confianza'])}</span>{real}</li>")
    tes = "" if sin_tesis else f"<h4 class='an-h'>Lo que dijimos</h4><ul class='news'>{''.join(lis)}</ul>"
    if partes:
        corto, resto = _previa_corta(doc.get("previa", ""), equipos)
        return corto, resto, tes
    return f"{_md(doc.get('previa', ''), equipos)}{tes}"


def analyst_record_html(au) -> str:
    from . import analyst
    if au is None or au.empty:
        return "<p class='note'>Aún no hay previas del analista con partido jugado. La primera es el Deportivo - Barcelona del 29/11.</p>"
    tr = analyst.track_record(au)
    head = (f"<div class='stat-row'><div class='stat'><span class='v'>{tr['aciertos']}/{tr['tesis']}</span><span class='l'>tesis acertadas</span></div>"
            f"<div class='stat'><span class='v'>{pct(tr['acierto'])}</span><span class='l'>acierto real (confianza media {pct(tr['confianza_media'])})</span></div>"
            f"<div class='stat'><span class='v'>{tr['brier']:.3f}</span><span class='l'>Brier de la confianza (menor es mejor)</span></div></div>") if tr else ""
    rows = []
    for partido, g in au.sort_values("fecha", ascending=False).groupby("partido", sort=False):
        lis = "".join(f"<li><span class='{ {'acierto': 'res-win', 'fallo': 'res-lose'}.get(t.estado, 'nd') }'>"
                      f"{ {'acierto': '✓', 'fallo': '✗', 'anulada': '↺'}.get(t.estado, '·') }</span> {e(t.tesis)} "
                      f"<span class='nd'>({pct(t.confianza)}; real {e(_real_txt(t.stat, t.real) or '–')})</span></li>" for t in g.itertuples())
        rows.append(f"<div class='combo'><div class='combo-head'><span class='eyebrow'>{e(partido)}</span></div><ul class='news'>{lis}</ul></div>")
    return head + "<div class='two'>" + "".join(rows[:6]) + "</div>"
