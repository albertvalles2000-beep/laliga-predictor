"""«Equipos en cifras» (Estadísticas, apartado Equipos; boceto A aprobado el 20/12/2026).

A la vista, un ranking por cifra (córners, faltas, tarjetas, tiros, pases…) con lo que hace cada equipo y lo que le hacen,
por partido o en total, en casa o fuera. Debajo, plegada, la tabla completa de pizarra con todo a la vez.

Las filas se generan aquí (con su escudo, como el resto del panel) y un JS propio de la sección las reordena y les pone
los valores de un JSON pequeño embebido (sin escudos). Solo temporada en curso, solo partidos jugados.
"""
from __future__ import annotations

import html
import json

import numpy as np
import pandas as pd

from . import crests, nombres
from .tema import pleg

e = html.escape

# k: clave · n: pestaña · g: grupo (etiqueta, solo en la primera de cada grupo) · f/c: botones de lado · u: unidad
# d: decimales por partido · dt: decimales en total · pct: es un porcentaje · sinT: no tiene total · solo: no tiene lado
CIFRAS = [
    {"k": "c", "n": "Córners", "g": "Balón parado y disciplina", "f": "A favor", "c": "En contra", "u": "córners", "d": 1},
    {"k": "f", "n": "Faltas", "f": "Hace", "c": "Le hacen", "u": "faltas", "d": 1},
    {"k": "y", "n": "Amarillas", "f": "Suyas", "c": "Del rival", "u": "amarillas", "d": 1},
    {"k": "r", "n": "Rojas", "f": "Suyas", "c": "Del rival", "u": "rojas", "d": 2},
    {"k": "off", "n": "Fueras de juego", "f": "Cae en", "c": "Provoca", "u": "fueras de juego", "d": 1},
    {"k": "s", "n": "Tiros", "g": "Ataque", "f": "Hace", "c": "Recibe", "u": "tiros", "d": 1},
    {"k": "st", "n": "A puerta", "f": "Hace", "c": "Recibe", "u": "tiros a puerta", "d": 1},
    {"k": "g", "n": "Goles", "f": "Marca", "c": "Encaja", "u": "goles", "d": 2},
    {"k": "xg", "n": "xG", "f": "Genera", "c": "Concede", "u": "goles esperados", "d": 2, "dt": 1},
    {"k": "cen", "n": "Centros", "f": "Pone", "c": "Le ponen", "u": "centros", "d": 1},
    {"k": "poss", "n": "Posesión", "g": "Balón", "solo": True, "u": "de posesión", "d": 0, "pct": True, "sinT": True},
    {"k": "pas", "n": "Pases", "f": "Da", "c": "Le dan", "u": "pases", "d": 0},
    {"k": "acc", "n": "Precisión de pase", "f": "Suya", "c": "Del rival", "u": "de pases buenos", "d": 1, "pct": True, "sinT": True},
    {"k": "ent", "n": "Entradas", "g": "Defensa", "f": "Hace", "c": "Le hacen", "u": "entradas", "d": 1},
    {"k": "int", "n": "Intercepciones", "f": "Hace", "c": "Le hacen", "u": "intercepciones", "d": 1},
    # 21/12/2026 (P10 y P11): «Goles y forma» y «Puntos remontados» de Temporada pasan aquí. `ext`: no salen de las filas de partido (los
    # calcula temporada_extra.cifras_extra); `ut`: lo que se lee bajo el nombre; `sub`: cabecera corta de la tabla; `sinS`: sin casa y fuera
    {"k": "forma", "n": "Forma", "g": "Resultados", "solo": True, "u": "puntos", "d": 0, "sinT": True, "ext": True, "sinS": True,
     "ut": "puntos en los últimos 5 partidos", "sub": "últimos 5"},
    {"k": "rem", "n": "Remontados", "f": "Remonta", "c": "Se le escapan", "u": "puntos", "d": 0, "sinT": True, "ext": True, "sinS": True,
     "ut": "puntos en lo que va de temporada", "sub": "puntos"},
]
# cabecera corta de la tabla completa
COL_N = {"c": "Córners", "f": "Faltas", "y": "Amarillas", "r": "Rojas", "off": "F. juego", "s": "Tiros", "st": "A puerta", "g": "Goles",
         "xg": "xG", "cen": "Centros", "poss": "Posesión", "pas": "Pases", "acc": "Precisión", "ent": "Entradas", "int": "Intercep.",
         "forma": "Forma", "rem": "Remontados"}
MIN_COBERTURA = 0.8     # una cifra sale si hay dato en al menos el 80 % de los partidos de cada liga (Segunda no tiene centros ni intercepciones en todos)


def _registros(pl: pd.DataFrame, tb: pd.DataFrame) -> pd.DataFrame:
    """Una fila por equipo y partido, con la cifra del equipo (_f) y la de su rival (_c)."""
    ex = {"c": "c", "f": "f", "y": "y", "r": "r", "st": "st", "off": "off", "xg": "xg"}
    base = {}
    if tb is not None and len(tb):
        b = tb[tb.match_id.isin(set(pl.match_id))].copy()
        b["acc"] = b.accuratePasses / b.totalPasses.replace(0, np.nan) * 100
        for c in ("totalPasses", "totalCrosses", "totalTackles", "interceptions"):
            if c not in b.columns:
                b[c] = np.nan
        for _, r in b.iterrows():
            base[(r.match_id, r.team)] = {"pas": r.totalPasses, "acc": r.acc, "cen": r.totalCrosses, "ent": r.totalTackles, "int": r.interceptions}
    filas = []
    for r in pl.itertuples():
        g = lambda c: getattr(r, c, np.nan)
        hp = g("hposs")
        for lado, o, eq, riv in (("h", "a", r.home, r.away), ("a", "h", r.away, r.home)):
            d = {"team": eq, "casa": lado == "h", "pts": 3 if g(f"ft{lado}g") > g(f"ft{o}g") else (1 if g(f"ft{lado}g") == g(f"ft{o}g") else 0),
                 "cs": int(g(f"ft{o}g") == 0)}
            for k, col in ex.items():
                d[k + "_f"] = g(f"{lado}{col}")
                d[k + "_c"] = g(f"{o}{col}")
            d["s_f"], d["s_c"] = g("hs" if lado == "h" else "as_"), g("as_" if lado == "h" else "hs")
            d["g_f"], d["g_c"] = g(f"ft{lado}g"), g(f"ft{o}g")
            ok = hp == hp and hp
            d["poss_f"] = (hp if lado == "h" else 100 - hp) if ok else np.nan
            d["poss_c"] = (100 - d["poss_f"]) if ok else np.nan
            mine, theirs = base.get((r.match_id, eq), {}), base.get((r.match_id, riv), {})
            for k in ("pas", "acc", "cen", "ent", "int"):
                d[k + "_f"] = mine.get(k, np.nan)
                d[k + "_c"] = theirs.get(k, np.nan)
            filas.append(d)
    if not filas:
        return pd.DataFrame()
    D = pd.DataFrame(filas)
    for c in D.columns:
        if c not in ("team", "casa"):
            D[c] = pd.to_numeric(D[c], errors="coerce")
    return D


def datos(pl: pd.DataFrame, tb: pd.DataFrame, extra: dict | None = None) -> tuple[dict, list]:
    """(JSON por equipo, cifras con datos). Medias sobre los partidos con dato; totales como suma; casa y fuera, medias.
    `extra`: {equipo: {"forma": puntos en los últimos 5, "rem": puntos remontados, "esc": puntos escapados}} (temporada_extra.cifras_extra)."""
    D = _registros(pl, tb)
    if D.empty:
        return {}, []
    hay = []
    for cf in CIFRAS:
        if cf.get("ext"):    # las que no salen de las filas de partido: salen si hay dato de la mitad de los equipos o más
            claves_x = {"forma": ("forma",), "rem": ("rem", "esc")}[cf["k"]]
            if extra and all(sum(1 for o in extra.values() if o.get(k) is not None) >= max(2, len(extra) // 2) for k in claves_x):
                hay.append(cf)
            continue
        cols = [cf["k"] + "_f"] + ([] if cf.get("solo") else [cf["k"] + "_c"])
        if all(D[c].notna().mean() >= MIN_COBERTURA for c in cols):
            hay.append(cf)
    claves = [cf["k"] + s for cf in hay if not cf.get("ext") for s in ("_f", "_c")]
    r = lambda v, d: None if pd.isna(v) else round(float(v), d)
    grp = D.groupby("team")
    out = {}
    for t, x in grp:
        o = {"pj": int(len(x)), "pts": int(x.pts.sum()), "cs": int(x.cs.sum()), "m": {}, "t": {}, "h": {}, "a": {}}
        for c in claves:
            o["m"][c] = r(x[c].mean(), 2)
            if not (c.startswith(("poss", "acc"))):
                dt = 1 if c.startswith("xg") else 0
                o["t"][c] = None if x[c].notna().sum() == 0 else round(float(x[c].sum()), dt) if dt else int(x[c].sum())
            for nom, sub in (("h", x[x.casa]), ("a", x[~x.casa])):
                o[nom][c] = r(sub[c].mean(), 2)
        for cf in hay:       # forma y remontados: un número por equipo (la remonta, «f»; lo que se le escapa, «c»)
            if cf.get("ext"):
                ex_ = (extra or {}).get(t, {})
                for suf, k_ in (("_f", "forma" if cf["k"] == "forma" else "rem"), ("_c", "esc")):
                    if cf["k"] == "forma" and suf == "_c":
                        continue
                    o["m"][cf["k"] + suf] = ex_.get(k_)
        out[t] = o
    return out, hay


def seccion(pl: pd.DataFrame, tb: pd.DataFrame, extra: dict | None = None) -> str:
    """La sección completa de Estadísticas: `<section id="est-equipos">`."""
    eq, hay = datos(pl, tb, extra)
    if not eq:
        return ""
    orden = sorted(eq, key=lambda t: -(eq[t]["m"].get("c_f") or 0))
    filas = "".join(
        f"<div class='eqc-row' data-t='{e(t)}' hidden><span class='n'></span>{crests.img(t, 20)}"
        f"<a class='eq-lk t' href='#{crests.tslug(t)}'>{e(nombres.corto(t))}</a>"
        f"<span class='trk'><i></i><u></u></span><span class='v'></span></div>" for t in orden)
    cfg = {"cifras": hay, "colN": COL_N}
    tabla = pleg("Ver la tabla completa", "<div class='eqc-tb' id='eqc-tb'></div>")
    blob = json.dumps({"cfg": cfg, "eq": {t: o for t, o in eq.items()},
                       "corto": {t: nombres.corto(t) for t in eq}}, ensure_ascii=False, separators=(",", ":"))
    return f"""<section class="panel st-sec eqc" id="est-equipos"><h2>Equipos en cifras</h2>
<p class="note eqc-intro">Lo que hace cada equipo y lo que le hacen, en medias por partido o en total, en casa o fuera, y cómo va de forma y de remontadas. Elige la cifra y ordena como quieras.</p>
<div class="eqc-chips" id="eqc-chips" role="group" aria-label="Cifra"></div>
<div class="eqc-ctrls">
<div class="eqc-seg" id="eqc-lado" role="group" aria-label="Lado"></div>
<div class="eqc-seg" id="eqc-modo" role="group" aria-label="Por partido o total"><button type="button" data-v="m" aria-pressed="true">Por partido</button><button type="button" data-v="t" aria-pressed="false">Total</button></div>
<div class="eqc-seg" id="eqc-sitio" role="group" aria-label="Dónde"><button type="button" data-v="todos" aria-pressed="true">Todos</button><button type="button" data-v="h" aria-pressed="false">En casa</button><button type="button" data-v="a" aria-pressed="false">Fuera</button></div>
<div class="eqc-seg" id="eqc-orden" role="group" aria-label="Orden"><button type="button" data-v="desc" aria-pressed="true">Más arriba</button><button type="button" data-v="asc" aria-pressed="false">Menos arriba</button></div>
</div>
<div class="eqc-lider" id="eqc-lider" aria-live="polite"></div>
<div class="eqc-rows" id="eqc-rows">{filas}</div>
<div class="eqc-ley"><span><i class="a"></i>Los tres primeros</span><span><i class="m"></i>Media de la liga</span></div>
{tabla}
<details class="pl-dd eqc-nota"><summary>Cómo se cuenta cada cifra</summary><div class="pl-in"><p class="note">«Le hacen» es la cifra del rival en los partidos de ese equipo (las faltas que le hacen, los córners que le sacan…). La posesión y la precisión de pase son medias de cada partido. Cada media cuenta solo los partidos de los que hay dato. La forma son los puntos de los últimos cinco partidos; los puntos remontados, los que suma un equipo en partidos en los que fue por detrás, y los que se le escapan, los que pierde en partidos en los que fue por delante (cuentan los partidos de los que tenemos el minuto de cada gol).</p></div></details>
<script type="application/json" id="eqc-datos">{blob.replace("</", "<\\/")}</script></section>"""


CSS = """
/* Equipos en cifras (20/12/2026, boceto A): ranking por cifra a la vista y la tabla completa plegada debajo */
.eqc > *, .eqc details.pl-dd, .eqc .pl-in { min-width: 0; max-width: 100%; }   /* la sección es una rejilla: sin esto la tabla ancha la ensancha */
.eqc .nu { text-transform: none; }   /* «xG» se escribe así, no «XG» */
.eqc .eqc-intro { margin: 0 0 12px; }
.eqc .eqc-chips { display: flex; gap: 6px; overflow-x: auto; padding-bottom: 6px; scrollbar-width: none; -webkit-overflow-scrolling: touch; overscroll-behavior-x: contain; }
/* 21/12/2026: como la fila de aspectos de «Cómo juega cada uno»: se desliza y el degradado del borde avisa de que hay más */
.eqc .eqc-chips::-webkit-scrollbar { display: none; }
.eqc .eqc-chips.mas { -webkit-mask-image: linear-gradient(90deg, #000 calc(100% - 44px), transparent); mask-image: linear-gradient(90deg, #000 calc(100% - 44px), transparent); }
.eqc .eqc-chips.mas-i { -webkit-mask-image: linear-gradient(270deg, #000 calc(100% - 44px), transparent); mask-image: linear-gradient(270deg, #000 calc(100% - 44px), transparent); }
.eqc .eqc-chips.mas.mas-i { -webkit-mask-image: linear-gradient(90deg, transparent, #000 44px, #000 calc(100% - 44px), transparent); mask-image: linear-gradient(90deg, transparent, #000 44px, #000 calc(100% - 44px), transparent); }
.eqc .eqc-chips button { flex: none; min-height: 40px; padding: 0 12px; border: 0; background: #f1f4f8; color: #12263a; cursor: pointer;
  font: 600 13px var(--display, sans-serif); letter-spacing: .06em; text-transform: uppercase; transition: background-color .15s, color .15s; }
.eqc .eqc-chips button:hover { background: #e2e8ef; }
.eqc .eqc-chips button[aria-pressed="true"] { background: #12263a; color: #fff; box-shadow: inset 0 -3px 0 #f0b23e; }
.eqc .eqc-chips .grp { flex: none; align-self: center; padding: 0 4px 0 10px; font: 600 11px var(--display, sans-serif); letter-spacing: .12em; text-transform: uppercase; color: #5a6673; }
.eqc .eqc-chips .grp:first-child { padding-left: 0; }
.eqc .eqc-ctrls { display: flex; flex-wrap: wrap; gap: 8px 14px; margin: 10px 0 16px; }
.eqc .eqc-seg { display: inline-flex; background: #f1f4f8; }
.eqc .eqc-seg button { min-height: 40px; padding: 0 12px; border: 0; background: transparent; color: #5a6673; cursor: pointer;
  font: 600 12px var(--display, sans-serif); letter-spacing: .06em; text-transform: uppercase; }
.eqc .eqc-seg button[aria-pressed="true"] { background: #fff; color: #12263a; box-shadow: inset 0 -3px 0 #f0b23e, 0 1px 3px rgba(18,38,58,.18); }
.eqc .eqc-seg button:disabled { opacity: .4; cursor: default; }
.eqc button:focus-visible { outline: 2px solid #f0b23e; outline-offset: 2px; }
.eqc .eqc-lider { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; gap: 16px; align-items: center; min-height: 92px; padding: 16px 18px; color: #fff;
  background: radial-gradient(120% 160% at 100% 0, #1d4468 0%, #12263a 60%); border-bottom: 4px solid #f0b23e; }
.eqc .eqc-lider .cr { width: 58px !important; height: 58px !important; --s: 58px; filter: drop-shadow(0 4px 10px rgba(0,0,0,.35)); }
.eqc .eqc-lider .q small { display: block; font: 600 11px var(--display, sans-serif); letter-spacing: .14em; text-transform: uppercase; color: #f0b23e; }
.eqc .eqc-lider .q b { display: block; font: 400 26px/1.1 var(--titular, var(--display)); letter-spacing: .02em; }
.eqc .eqc-lider .q b a.eq-lk { color: #fff; text-decoration: none !important; }
.eqc .eqc-lider .q span { font-size: 13px; color: #b3c1d0; }
.eqc .eqc-lider .v { text-align: right; }
.eqc .eqc-lider .v b { display: block; font: 400 48px/1 var(--titular, var(--display)); letter-spacing: .01em; font-variant-numeric: tabular-nums; }
.eqc .eqc-lider .v span { font: 600 12px var(--display, sans-serif); letter-spacing: .06em; text-transform: uppercase; color: #b3c1d0; }
.eqc .eqc-rows { margin-top: 6px; }
.eqc .eqc-row { display: grid; grid-template-columns: 26px 22px minmax(84px, 130px) minmax(0, 1fr) 62px; gap: 8px; align-items: center; min-height: 36px; border-bottom: 1px solid var(--line, #dbe1e7); }
.eqc .eqc-row[hidden] { display: none; }
.eqc .eqc-row:last-child { border-bottom: 0; }
.eqc .eqc-row .n { font: 700 13px var(--display, sans-serif); color: #5a6673; text-align: center; font-variant-numeric: tabular-nums; }
.eqc .eqc-row .n.pod { background: #f0b23e; color: #12263a; padding: 2px 0; }
.eqc .eqc-row .cr { width: 20px !important; height: 20px !important; --s: 20px; }
.eqc .eqc-row a.t { font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; padding: 2px 4px; margin-left: -4px; color: inherit; text-decoration: none; min-width: 0; }
.eqc .eqc-row .trk { position: relative; height: 12px; background: #f1f4f8; }
.eqc .eqc-row .trk i { position: absolute; left: 0; top: 0; bottom: 0; width: 0; background: #1b3550; transition: width .45s ease; }
.eqc .eqc-row.top .trk i { background: #f0b23e; }
.eqc .eqc-row .trk u { position: absolute; top: -4px; bottom: -4px; width: 2px; background: #14202b; opacity: .55; text-decoration: none; }
.eqc .eqc-row .v { text-align: right; font: 700 15px var(--display, sans-serif); font-variant-numeric: tabular-nums; }
.eqc .eqc-ley { display: flex; flex-wrap: wrap; gap: 6px 16px; margin-top: 10px; font-size: 12px; color: #5a6673; }
.eqc .eqc-ley span { display: inline-flex; align-items: center; gap: 6px; }
.eqc .eqc-ley .m { width: 2px; height: 14px; background: #14202b; opacity: .55; }
.eqc .eqc-ley .a { width: 14px; height: 10px; background: #f0b23e; }
.eqc .eqc-tb .eqc-ctrls { margin-top: 0; }
.eqc .eqc-tw { overflow-x: auto; -webkit-overflow-scrolling: touch; overscroll-behavior-x: contain; }
.eqc table.eqc-t { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; min-width: 1060px; }
.eqc table.eqc-t th { background: #12263a; color: #fff; font: 600 11.5px var(--display, sans-serif); letter-spacing: .06em; text-transform: uppercase; padding: 9px 7px;
  text-align: right; cursor: pointer; white-space: nowrap; user-select: none; position: relative; }
.eqc table.eqc-t th.l { text-align: left; cursor: default; }
.eqc table.eqc-t th small { display: block; font-weight: 500; letter-spacing: .04em; text-transform: none; color: #b3c1d0; font-size: 10.5px; }
.eqc table.eqc-t th[aria-sort] { box-shadow: inset 0 -3px 0 #f0b23e; background: #0b1a2a; }
.eqc table.eqc-t th[aria-sort="descending"]::after { content: " ▼"; color: #f0b23e; font-size: 9px; }
.eqc table.eqc-t th[aria-sort="ascending"]::after { content: " ▲"; color: #f0b23e; font-size: 9px; }
.eqc table.eqc-t td { padding: 7px; border-bottom: 1px solid var(--line, #dbe1e7); text-align: right; font: 600 14px var(--display, sans-serif); white-space: nowrap; }
.eqc table.eqc-t td.l { text-align: left; font: 600 14px var(--body, sans-serif); }
.eqc table.eqc-t td.l > span { display: inline-flex; align-items: center; gap: 7px; }
.eqc table.eqc-t td .cr { width: 18px !important; height: 18px !important; --s: 18px; }
.eqc table.eqc-t td.rk { color: #5a6673; width: 28px; text-align: center; }
.eqc table.eqc-t td.on { background: #f1f4f8; }
.eqc table.eqc-t td.p1, .eqc table.eqc-t td.p2, .eqc table.eqc-t td.p3 { background: #fdf1d8; box-shadow: inset 3px 0 0 #f0b23e; }
.eqc table.eqc-t td.l.eq, .eqc table.eqc-t th.l.eq { position: sticky; left: 0; z-index: 1; background: #fff; }
.eqc table.eqc-t th.l.eq { background: #12263a; }
.eqc table.eqc-t tbody tr:hover td { background: #f6f8fa; }
.eqc table.eqc-t tbody tr:hover td.p1, .eqc table.eqc-t tbody tr:hover td.p2, .eqc table.eqc-t tbody tr:hover td.p3 { background: #fdf1d8; }
.eqc table.eqc-t a.eq-lk { color: inherit; text-decoration: none; }
@keyframes eqcIn { from { opacity: 0; transform: translateY(6px); } }
@media (prefers-reduced-motion: no-preference) {
  .eqc .eqc-rows.go .eqc-row { animation: eqcIn .35s ease backwards; animation-delay: calc(var(--i, 0) * 18ms); }
  .eqc .eqc-tb tbody tr { animation: eqcIn .3s ease backwards; animation-delay: calc(var(--i, 0) * 15ms); }
}
@media (prefers-reduced-motion: reduce) { .eqc .eqc-row .trk i { transition: none; } }
@media (max-width: 720px) {
  .eqc .eqc-lider { grid-template-columns: auto minmax(0, 1fr); }
  .eqc .eqc-lider .v { grid-column: 1 / -1; text-align: left; display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; }
  .eqc .eqc-lider .v b { font-size: 40px; }
  .eqc .eqc-chips button, .eqc .eqc-seg button { min-height: 44px; }
  .eqc .eqc-row { min-height: 44px; }
}
@media (max-width: 460px) {
  .eqc .eqc-ctrls { gap: 8px; }
  .eqc .eqc-seg button { padding: 0 9px; font-size: 11.5px; letter-spacing: .04em; }
  .eqc .eqc-row { grid-template-columns: 24px 20px minmax(64px, 106px) minmax(0, 1fr) 52px; gap: 6px; }
  .eqc .eqc-row .v { font-size: 14px; }
}
"""

JS = r"""<script>
(() => {   // Equipos en cifras (20/12/2026): solo toca su sección, nunca recorre el documento
  const sec = document.getElementById('est-equipos'), jd = document.getElementById('eqc-datos');
  if (!sec || !jd || !sec.classList.contains('eqc')) return;
  let J; try { J = JSON.parse(jd.textContent); } catch (_) { return; }
  const CF = J.cfg.cifras, EQ = J.eq, CORTO = J.corto;
  const q = id => document.getElementById(id);
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const fmt = (v, d, pct) => {
    if (v == null || isNaN(v)) return '–';
    const p = Number(v).toFixed(d).split('.'); p[0] = p[0].replace(/\B(?=(\d{3})+(?!\d))/g, '.');
    return p.join(',') + (pct ? ' %' : '');
  };
  const nm = cf => cf.k === 'xg' ? '<span class="nu">xG</span>' : esc(cf.n);
  const cifra = k => CF.find(c => c.k === k);
  const st = {cifra: CF.some(c => c.k === 'c') ? 'c' : CF[0].k, lado: 'f', modo: 'm', sitio: 'todos', orden: 'desc'};
  const stB = {lado: 'f', modo: 'm', col: 'pts', asc: false};
  const rows = {}; sec.querySelectorAll('.eqc-row').forEach(r => { rows[r.dataset.t] = r; });
  const clave = (cf, lado) => cf.k + '_' + (cf.solo ? 'f' : lado);
  const valor = (t, cf, lado, modo, sitio) => {
    const k = clave(cf, lado), o = EQ[t];
    if (sitio !== 'todos') return (o[sitio] || {})[k];
    return ((modo === 't' && !cf.sinT) ? o.t : o.m)[k];
  };
  const dec = (cf, modo) => modo === 't' ? (cf.dt != null ? cf.dt : 0) : cf.d;
  // escudo ya montado en el servidor: se copia en vez de repetirlo dentro del JSON
  const escudo = t => { const c = rows[t] && rows[t].querySelector('.cr'); return c ? c.outerHTML : ''; };

  function pintaChips() {
    let h = '';
    CF.forEach(cf => {
      if (cf.g) h += `<span class="grp">${esc(cf.g)}</span>`;
      h += `<button type="button" data-k="${cf.k}" aria-pressed="${cf.k === st.cifra}">${nm(cf)}</button>`;
    });
    const ch = q('eqc-chips'); ch.innerHTML = h;
    const borde = () => { ch.classList.toggle('mas', ch.scrollLeft + ch.clientWidth < ch.scrollWidth - 4); ch.classList.toggle('mas-i', ch.scrollLeft > 4); };
    if (!ch._b) { ch._b = 1; ch.addEventListener('scroll', borde, {passive: true}); addEventListener('resize', borde); }
    const on = ch.querySelector('[aria-pressed="true"]');
    if (on && ch.scrollWidth > ch.clientWidth) ch.scrollLeft = Math.max(0, on.offsetLeft - (ch.clientWidth - on.offsetWidth) / 2);
    borde(); setTimeout(borde, 60);
  }
  function pintaControles() {
    const cf = cifra(st.cifra), el = q('eqc-lado');
    if (cf.solo) { st.lado = 'f'; el.innerHTML = '<button type="button" disabled aria-pressed="true">Suya</button>'; }
    else el.innerHTML = `<button type="button" data-v="f" aria-pressed="${st.lado === 'f'}">${esc(cf.f)}</button><button type="button" data-v="c" aria-pressed="${st.lado === 'c'}">${esc(cf.c)}</button>`;
    if (cf.sinS) st.sitio = 'todos';
    const sinT = cf.sinT || st.sitio !== 'todos';
    if (sinT) st.modo = 'm';
    q('eqc-modo').querySelectorAll('button').forEach(b => {
      b.setAttribute('aria-pressed', String(b.dataset.v === st.modo));
      b.disabled = b.dataset.v === 't' && sinT;
      b.title = b.disabled ? (cf.sinT ? 'Esta cifra va en media' : 'Casa y fuera van por partido') : '';
    });
    q('eqc-sitio').querySelectorAll('button').forEach(b => { b.setAttribute('aria-pressed', String(b.dataset.v === st.sitio)); b.disabled = !!cf.sinS && b.dataset.v !== 'todos'; });
    q('eqc-orden').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.v === st.orden)));
  }
  // 25/12/2026: al cambiar de cifra o de orden, cada equipo se desliza a su puesto (window.LabFlip, futbol/anima.py)
  function pintaA(anima) {
    if (anima && window.LabFlip) window.LabFlip(q('eqc-rows'), () => { q('eqc-rows').classList.remove('go'); ordenaA(false); }, r => r.dataset.t, r => r.querySelector('.v'));
    else ordenaA(anima);
  }
  function ordenaA(anima) {
    const cf = cifra(st.cifra); pintaControles();
    const L = Object.keys(EQ).map(t => ({t, v: valor(t, cf, st.lado, st.modo, st.sitio)})).filter(x => x.v != null);
    L.sort((a, b) => st.orden === 'desc' ? b.v - a.v : a.v - b.v);
    const max = Math.max.apply(null, L.map(x => x.v)) || 1;
    const media = L.reduce((s, x) => s + x.v, 0) / (L.length || 1);
    const d = dec(cf, st.modo);
    const unidad = (cf.solo ? '' : (st.lado === 'f' ? cf.f : cf.c).toLowerCase() + ' · ') + (cf.ut ? cf.ut : st.modo === 't' ? 'en total' : (cf.pct ? 'media' : 'por partido'))
      + (st.sitio === 'h' ? ' en casa' : st.sitio === 'a' ? ' fuera' : '');
    const p = L[0], lid = q('eqc-lider');
    if (p) {
      const e0 = rows[p.t] && rows[p.t].querySelector('.cr');
      const c = e0 ? e0.cloneNode(true) : null;
      if (c) { if (c.tagName.toLowerCase() === 'svg') { c.setAttribute('width', 58); c.setAttribute('height', 58); } else c.style.setProperty('--s', '58px'); }
      lid.innerHTML = `<span class="esc"></span><div class="q"><small>${st.orden === 'desc' ? 'El que más' : 'El que menos'}</small><b><a class="eq-lk" href="#${esc(rows[p.t].querySelector('a').getAttribute('href').slice(1))}">${esc(CORTO[p.t])}</a></b><span>${esc(cf.n)} · ${esc(unidad)}</span></div>`
        + `<div class="v"><b>${fmt(p.v, d, cf.pct)}</b><span>Media de la liga: ${fmt(media, d, cf.pct)}</span></div>`;
      if (c) lid.querySelector('.esc').replaceWith(c);
    } else lid.innerHTML = '<div class="q"><span>Sin datos de esta cifra.</span></div>';
    const cont = q('eqc-rows'), vis = new Set(L.map(x => x.t));
    L.forEach((x, i) => {
      const r = rows[x.t]; r.hidden = false; r.style.setProperty('--i', i);
      r.classList.toggle('top', i < 3);
      const n = r.querySelector('.n'); n.textContent = i + 1; n.classList.toggle('pod', i < 3);
      r.querySelector('.trk i').style.width = Math.max(1.5, 100 * x.v / max).toFixed(1) + '%';
      r.querySelector('.trk u').style.left = (100 * media / max).toFixed(1) + '%';
      const v = fmt(x.v, d, cf.pct); r.querySelector('.v').textContent = v;
      r.title = `${CORTO[x.t]}: ${v} ${cf.u}`;
      cont.appendChild(r);
    });
    Object.keys(rows).forEach(t => { if (!vis.has(t)) rows[t].hidden = true; });
    if (anima) { cont.classList.remove('go'); void cont.offsetWidth; cont.classList.add('go'); }
  }

  function tabla() {
    const cfo = stB.col === 'pts' || stB.col === 'cs' ? null : cifra(stB.col);
    const L = Object.keys(EQ).map(t => ({t, o: EQ[t],
      s: stB.col === 'pj' ? EQ[t].pj : stB.col === 'pts' ? EQ[t].pts : stB.col === 'cs' ? EQ[t].cs : valor(t, cfo, stB.lado, stB.modo, 'todos')}));
    L.sort((a, b) => { const A = a.s == null ? -1e9 : a.s, B = b.s == null ? -1e9 : b.s; return stB.asc ? A - B : B - A; });
    const sub = cf => cf.solo ? (cf.sub || 'media') : (stB.lado === 'f' ? cf.f : cf.c).toLowerCase() + (cf.sub ? ' · ' + cf.sub : cf.sinT ? ' · media' : stB.modo === 't' ? ' · total' : ' · por partido');
    const th = c => ` data-c="${c}"` + (stB.col === c ? ` aria-sort="${stB.asc ? 'ascending' : 'descending'}"` : '');
    let h = `<div class="eqc-ctrls"><div class="eqc-seg" id="eqc-ladoB" role="group" aria-label="Lado"><button type="button" data-v="f" aria-pressed="${stB.lado === 'f'}">Lo que hace</button><button type="button" data-v="c" aria-pressed="${stB.lado === 'c'}">Lo que le hacen</button></div>`
      + `<div class="eqc-seg" id="eqc-modoB" role="group" aria-label="Por partido o total"><button type="button" data-v="m" aria-pressed="${stB.modo === 'm'}">Por partido</button><button type="button" data-v="t" aria-pressed="${stB.modo === 't'}">Total</button></div></div>`
      + `<div class="eqc-tw"><table class="eqc-t"><thead><tr><th class="l">#</th><th class="l eq">Equipo</th><th${th('pj')}>PJ</th><th${th('pts')}>Pts</th>`
      + CF.map(cf => `<th${th(cf.k)}>${cf.k === 'xg' ? '<span class="nu">xG</span>' : esc(J.cfg.colN[cf.k])}<small>${esc(sub(cf))}</small></th>`).join('') + `<th${th('cs')}>Porterías<small>a cero</small></th></tr></thead><tbody>`;
    L.forEach((x, i) => {
      const cl = c => stB.col === c ? (i < 3 ? ' class="p' + (i + 1) + '"' : ' class="on"') : '';
      h += `<tr style="--i:${i}"><td class="rk">${i + 1}</td><td class="l eq"><span>${escudo(x.t)}<a class="eq-lk" href="${esc(rows[x.t].querySelector('a').getAttribute('href'))}">${esc(CORTO[x.t])}</a></span></td>`
        + `<td${cl('pj')}>${x.o.pj}</td><td${cl('pts')}>${x.o.pts}</td>`
        + CF.map(cf => `<td${cl(cf.k)}>${fmt(valor(x.t, cf, stB.lado, stB.modo, 'todos'), dec(cf, cf.sinT ? 'm' : stB.modo), cf.pct)}</td>`).join('')
        + `<td${cl('cs')}>${x.o.cs}</td></tr>`;
    });
    return h + '</tbody></table></div><p class="note">Toca una columna para ordenar; otra vez, al revés. Pts y porterías a cero son de toda la temporada.</p>';
  }
  let tbHecha = false;
  const pintaB = () => { const w = q('eqc-tb'); if (!w) return; const f = () => { w.innerHTML = tabla(); };
    if (tbHecha && window.LabFlip) window.LabFlip(w, f, r => r.querySelector('.eq-lk').getAttribute('href'), r => r.querySelector('td.on, td[class^="p"]')); else f();
    tbHecha = true; };
  const dd = sec.querySelector('details.pl-dd');
  if (dd) dd.addEventListener('toggle', () => { if (dd.open && !tbHecha) pintaB(); });

  sec.addEventListener('click', ev => {
    const b = ev.target.closest('button'); if (!b || b.disabled) return;
    const id = b.parentNode.id;
    if (id === 'eqc-chips' && b.dataset.k) { st.cifra = b.dataset.k; pintaChips(); pintaA(true); }
    else if (id === 'eqc-lado') { st.lado = b.dataset.v; pintaA(true); }
    else if (id === 'eqc-modo') { st.modo = b.dataset.v; pintaA(true); }
    else if (id === 'eqc-sitio') { st.sitio = b.dataset.v; pintaA(true); }
    else if (id === 'eqc-orden') { st.orden = b.dataset.v; pintaA(true); }
    else if (id === 'eqc-ladoB') { stB.lado = b.dataset.v; pintaB(); }
    else if (id === 'eqc-modoB') { stB.modo = b.dataset.v; pintaB(); }
  });
  q('eqc-tb').addEventListener('click', ev => {
    const th = ev.target.closest('th[data-c]'); if (!th) return;
    const c = th.dataset.c;
    if (stB.col === c) stB.asc = !stB.asc; else { stB.col = c; stB.asc = false; }
    pintaB();
  });
  pintaChips(); pintaA(false);
  // la primera vez que se ve la sección, las filas entran y las barras crecen
  if ('IntersectionObserver' in window) {
    const io = new IntersectionObserver(es => { if (es.some(x => x.isIntersecting)) { io.disconnect(); const cont = q('eqc-rows'), bs = cont.querySelectorAll('.trk i'), w = [];
      bs.forEach(i => { w.push(i.style.width); i.style.width = '0'; }); cont.classList.remove('go'); void cont.offsetWidth; cont.classList.add('go');
      requestAnimationFrame(() => requestAnimationFrame(() => bs.forEach((i, k) => { i.style.width = w[k]; }))); } }, {threshold: .15});
    io.observe(q('eqc-rows'));
  }
})();
</script>"""
