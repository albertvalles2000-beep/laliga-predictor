"""Todos los partidos de un entrenador en la ficha de entrenador (20/12/2026, pedido del usuario: «en la ficha de entrenador tiene
que salir todos los partidos que ha jugado»).

1. `dd_actual`: con el club de ahora, un desplegable con todos sus partidos agrupados por temporada (de la más reciente a la más
   antigua, cada una con P, V, E, D y puntos por partido). A la vista siguen los diez últimos (los pone `coach_page`).
2. `etapas` + `cifras_etapa` + `total_html` (21/12/2026, P24: ya no es un bloque aparte, «En otros banquillos de Primera y Segunda»; las cifras de
   cada club van dentro de su etapa de «Su trayectoria en los banquillos»). Sus etapas anteriores (las de la trayectoria) en clubes que tenemos en
   las bases de Primera (desde 2000) y de Segunda (desde 2021-22), con sus partidos de liga entre las fechas de la etapa. Solo se
   cuenta una etapa si las fechas son exactas (al día o al mes): una fecha con solo el año (Wikidata la guarda como 1 de enero)
   no vale, para no apuntarle partidos que pueden no ser suyos.

Para no engordar el panel (hay una ficha por equipo), los partidos no van como HTML: cada desplegable lleva un JSON pequeño y el
script los monta al abrirlo. Los escudos salen de `crests.img` (que registra su CSS) y el script solo pone la clase."""
from __future__ import annotations

import html
import json
import re
import sqlite3
import urllib.parse

import pandas as pd

from . import config
from . import nombres as N

e = html.escape
_C: dict = {}
_LIGAS = (("P", "Primera", "data/futbol.db"), ("S", "Segunda", "data/segunda/futbol.db"))
_COLS = "match_id, season, date, home, away, played, fthg, ftag"


def _f(v: float) -> str:
    return f"{v:.2f}".replace(".", ",")


def _cap1(t: str) -> str:
    return t[:1].upper() + t[1:]


def _vyd(x: dict) -> str:
    return (f"{x['g']} {'victoria' if x['g'] == 1 else 'victorias'}, {x['e']} {'empate' if x['e'] == 1 else 'empates'}, "
            f"{x['p']} {'derrota' if x['p'] == 1 else 'derrotas'}")


def _base(cod: str) -> pd.DataFrame:
    """Los partidos jugados de una de las dos bases, en solo lectura (como `equipo_extra._otra_liga`)."""
    k = "db" + cod
    if k not in _C:
        ruta = next(p for c, _, p in _LIGAS if c == cod)
        try:
            con = sqlite3.connect(f"file:{config.ROOT / ruta}?mode=ro", uri=True)
            try:
                df = pd.read_sql(f"SELECT {_COLS} FROM matches WHERE played = 1", con)
            finally:
                con.close()
            df["date"] = pd.to_datetime(df["date"])
            df = df[df.fthg.notna() & df.ftag.notna()]
        except Exception:
            df = pd.DataFrame(columns=_COLS.split(", "))
        _C[k] = df
    return _C[k]


# ------------------------------------------------------------------------------------------------------------ datos
def _crest_id(team: str) -> str | None:
    from . import crests
    m = re.search(r"crx-([\w-]+)", crests.img(team, 22))
    return m[1] if m else None


def _href(mid: str, season: str, cod: str, fichas: set, cur_season: str) -> str:
    """Enlace al partido: su ficha (o el acta) si la hay en este panel. Las temporadas pasadas no tienen: sin enlace."""
    if cod != ("S" if config.SEGUNDA else "P"):
        return ""
    from . import report as R
    sl = R.slug(mid)
    if sl in fichas:
        return f"#{sl}"
    if f"{sl}-final" in fichas:
        return f"#{sl}-final"
    return f"#a/{urllib.parse.quote(mid)}" if season == cur_season else ""


def _filas(df: pd.DataFrame, nombres: set[str], cod: str, fichas: set, cur_season: str) -> tuple[list, dict]:
    """Partidos de `nombres` en `df` (más reciente primero): [temporada, fecha, rival, casa, goles a favor, en contra, enlace]."""
    out, riv = [], {}
    d = df[df.home.isin(nombres) | df.away.isin(nombres)].sort_values(["date", "match_id"], ascending=False)
    for r in d.itertuples():
        casa = r.home in nombres
        rv = r.away if casa else r.home
        a, c = (r.fthg, r.ftag) if casa else (r.ftag, r.fthg)
        if rv not in riv:
            riv[rv] = [N.corto(rv), _crest_id(rv)]
        out.append([r.season, f"{r.date:%Y-%m-%d}", rv, 1 if casa else 0, int(a), int(c), _href(r.match_id, r.season, cod, fichas, cur_season)])
    return out, riv


def _dd(filas: list, riv: dict, club: str, boton: str, cls: str = "") -> str:
    """Desplegable que monta sus partidos al abrirlo: los datos van en un JSON dentro."""
    ids = {}
    for f in filas:
        ids.setdefault(f[2], len(ids))
    datos = {"t": club, "r": [[k] + riv[k] for k in ids], "p": [[f[0], f[1], ids[f[2]], f[3], f[4], f[5], f[6]] for f in filas]}
    js = json.dumps(datos, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return (f"<details class='pl-dd en-dd {cls}'><summary>{e(boton)}</summary><div class='en-dd-b'>"
            f"<script type='application/json' class='en-js'>{js}</script></div></details>")


def _suma(filas: list) -> dict:
    g = sum(f[4] > f[5] for f in filas); em = sum(f[4] == f[5] for f in filas)
    n = len(filas)
    return {"n": n, "g": g, "e": em, "p": n - g - em, "pts": 3 * g + em, "gf": sum(f[4] for f in filas), "gc": sum(f[5] for f in filas)}


def _boton(n: int) -> str:
    return N.letra9(f"Ver sus {n} partidos")


# ------------------------------------------------------------------------------------------------------ 1 · el de ahora
def dd_actual(m: pd.DataFrame, team: str, fichas: set, visibles: int = 10) -> str:
    """Todos los partidos de `m` (ya filtrados: los suyos con este equipo) plegados y por temporada. Si no hay más que los
    que ya se ven, no sale nada."""
    if len(m) <= visibles:
        return ""
    cur = m.season.max()
    filas, riv = _filas(m, {team}, "S" if config.SEGUNDA else "P", fichas, cur)
    return _dd(filas, riv, team, _boton(len(filas)))


# --------------------------------------------------------------------------------------------- 2 · otros banquillos
def _exacta(s: str | None) -> pd.Timestamp | None:
    """Una fecha de Wikidata que vale: con día o con mes. Las de solo año (1 de enero) no."""
    try:
        if not s or len(s) < 10:
            return None
        t = pd.Timestamp(s)
    except Exception:
        return None
    return None if (t.month, t.day) == (1, 1) else t


def _nombres_club(club: str, cod: str) -> set[str]:
    from . import jugadores as J
    k = ("nc", club, cod)
    if k not in _C:
        df = _base(cod)
        todos = set(df.home) | set(df.away)
        _C[k] = {t for t in todos if J._mismo(club, t)}
    return _C[k]


def etapas(cl: list[dict], team: str, fichas: set, cur_season: str) -> list[dict]:
    """Las etapas anteriores de `cl` (de la más reciente a la más antigua) con los partidos de liga que tenemos de ellas."""
    from . import jugadores as J
    out = []
    for i_, c in enumerate(cl):
        club, fin = c.get("club"), c.get("fin")
        if not club or not fin or (not c.get("fin") and J._mismo(club, team)):
            continue                       # sin fin: la de ahora (ya cubierta arriba) o una abierta sin fiar en otro club
        a, b = _exacta(c.get("ini")), _exacta(fin)
        if a is None or b is None or b < a:
            continue
        filas, riv, ligas, nom, parcial = [], {}, [], None, None
        for cod, lg, _ in _LIGAS:
            ns = _nombres_club(club, cod)
            if not ns:
                continue
            df = _base(cod)
            # fin con el día 1 (fin de mes con precisión de mes): el partido de ese día puede ser del siguiente; se queda fuera
            sel = df[(df.date >= a) & ((df.date < b) if b.day == 1 else (df.date <= b))]
            f, r = _filas(sel, ns, cod, fichas, cur_season)
            if f:
                filas += f; riv.update(r); ligas.append(lg)
                if a < df.date.min():      # la etapa empezó antes de lo que tenemos de esa liga: la cuenta queda corta
                    parcial = df.sort_values("date").season.iloc[0]
                nom = nom or sorted(ns, key=lambda t: -len(sel[(sel.home == t) | (sel.away == t)]))[0]
        if not filas:
            continue
        filas.sort(key=lambda f: f[1], reverse=True)
        out.append({"i": i_, "club": nom, "ini": a, "fin": b, "ligas": ligas, "parcial": parcial, "filas": filas, "riv": riv, **_suma(filas)})
    return out


def _anios(a: pd.Timestamp, b: pd.Timestamp) -> str:
    return f"{a.year}" if a.year == b.year else f"{a.year}–{b.year}"


def cifras_etapa(x: dict) -> str:
    """Las cifras de una etapa anterior (partidos, V, E, D, puntos por partido y goles) y, plegados, sus partidos, para ponerlas dentro de su
    etapa de «Su trayectoria en los banquillos» (P24, 21/12/2026)."""
    w = lambda v: f"{100 * v / x['n']:.1f}%"
    club = x["club"]
    return (f"<div class='en-st'><span class='en-st-n'><b>{x['n']}</b><small>{'partido' if x['n'] == 1 else 'partidos'}</small></span>"
            f"<span class='en-st-b'><span class='en-bar' role='img' aria-label='{x['g']} victorias, {x['e']} empates, {x['p']} derrotas'>"
            f"<i class='fG' style='width:{w(x['g'])}'>{x['g'] or ''}</i><i class='fE' style='width:{w(x['e'])}'>{x['e'] or ''}</i>"
            f"<i class='fP' style='width:{w(x['p'])}'>{x['p'] or ''}</i></span></span>"
            f"<span class='en-st-n'><b>{_f(x['pts'] / x['n'])}</b><small>puntos por partido</small></span>"
            f"<span class='en-st-n'><b>{x['gf']}-{x['gc']}</b><small>goles</small></span></div>"
            f"<p class='en-st-l'>{_cap1(N.letra9(_vyd(x)))} en {' y '.join(x['ligas'])}"
            + (f" (solo desde {e(x['parcial'])})" if x["parcial"] else "") + ".</p>"
            + (_dd(x["filas"], x["riv"], club, _boton(x["n"])) if x["n"] else ""))


def total_html(es: list[dict], actual: tuple[int, int] = (0, 0)) -> str:
    """La línea con el total de todos sus banquillos (`actual` = (partidos, puntos) con el equipo de ahora) y la nota de lo que cuenta."""
    if not es:
        return ""
    n = sum(x["n"] for x in es) + actual[0]
    pts = sum(x["pts"] for x in es) + actual[1]
    ligas = {lg for x in es for lg in x["ligas"]}
    if actual[0]:
        ligas.add("Segunda" if config.SEGUNDA else "Primera")
    lg_t = " y ".join(l for l in ("Primera", "Segunda") if l in ligas)
    return (f"<p class='en-tot'>En {lg_t}, con todos sus banquillos: <b>{N.letra9(str(n)) if n < 10 else n}</b> partidos, <b>{_f(pts / n)}</b> puntos por partido.</p>")


NOTA_ETAPAS = ("Las cifras de cada club cuentan solo las etapas con fecha exacta, al día o al mes, y los partidos de liga que tenemos "
               "(Primera desde el año 2000, Segunda desde 2021-22). Un banquillo en otra categoría o en el extranjero no lleva cifras.")


# ---------------------------------------------------------------------------------------------------- estilos y script
CSS = """
.en-dd { margin-top: 12px; }
.en-dd-b { padding-top: 6px; }
.en-tmp { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 12px; margin: 16px 0 8px; padding: 6px 0 6px 10px; border-left: 4px solid #f0b23e; font: 600 13px var(--display); color: var(--muted, #5a6673); }
.en-tmp:first-child { margin-top: 4px; }
.en-tmp b { font: 400 20px var(--titular, var(--display)); color: #12263a; letter-spacing: .01em; }
.en-tmp span.fG { color: var(--good); } .en-tmp span.fP { color: var(--bad); } .en-tmp span.fE { color: #6b7886; }
span.en-p { cursor: default; } span.en-p:hover { transform: none; }
.en-tot { margin: 0 0 12px; text-align: left; } .en-tot b { font: 400 20px var(--titular, var(--display)); color: #12263a; }
.en-st { display: grid; grid-template-columns: 64px minmax(90px, 1fr) 84px 64px; gap: 4px 14px; align-items: center; margin: 10px 0 4px; max-width: 560px; }
.en-st-n { display: grid; justify-items: start; } .en-st-n b { font: 400 20px var(--titular, var(--display)); color: #12263a; }
.en-st-n small { font: 600 11px var(--display); color: var(--muted, #5a6673); }
.en-st-b .en-bar { margin: 0; }
.en-st-l { margin: 4px 0 0; font-size: 12.5px; color: var(--muted, #5a6673); text-align: left; }
.jp-rc-t .en-dd { margin-top: 8px; }
@media (max-width: 640px) { .en-st { grid-template-columns: repeat(3, minmax(0, 1fr)); } .en-st-b { grid-column: 1 / -1; grid-row: 2; } }
"""

JS = r"""(() => {
  if (window.EnPart) return; window.EnPart = 1;
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const num = v => v.toFixed(2).replace(".", ",");
  function monta(w) {
    if (w._ok) return; const j = w.querySelector(".en-js"); if (!j) return; w._ok = 1;
    const D = JSON.parse(j.textContent), cur = {}; const T = D.t; let h = "";
    D.p.forEach(p => { (cur[p[0]] = cur[p[0]] || []).push(p); });
    Object.keys(cur).sort().reverse().forEach(s => {
      const ps = cur[s], n = ps.length; let g = 0, em = 0;
      ps.forEach(p => { if (p[4] > p[5]) g++; else if (p[4] === p[5]) em++; });
      const pe = n - g - em;
      h += `<h5 class="en-tmp"><b>${esc(s)}</b><span>${n} partidos</span><span class="fG">${g} V</span><span class="fE">${em} E</span><span class="fP">${pe} D</span><span>${num((3 * g + em) / n)} puntos por partido</span></h5><div class="en-ps">`;
      ps.forEach(p => {
        const r = D.r[p[2]], k = p[4] > p[5] ? "G" : p[4] === p[5] ? "E" : "P", casa = p[3] === 1;
        const ti = `${casa ? T : r[0]} ${casa ? p[4] : p[5]}-${casa ? p[5] : p[4]} ${casa ? r[0] : T} (${p[1].split("-").reverse().join("/")})`;
        const cr = r[2] ? `<i class="cr crx crx-${r[2]}" style="--s:22px" aria-hidden="true"></i>` : "";
        const ct = `${cr}<b>${p[4]}-${p[5]}</b><small>${casa ? "casa" : "fuera"}</small>`;
        h += p[6] ? `<a class="en-p f${k}" href="${esc(p[6])}" title="${esc(ti)}">${ct}</a>` : `<span class="en-p f${k}" title="${esc(ti)}">${ct}</span>`;
      });
      h += "</div>";
    });
    j.insertAdjacentHTML("afterend", h); j.remove();
  }
  document.addEventListener("toggle", ev => { const w = ev.target; if (w.classList && w.classList.contains("en-dd") && w.open) monta(w); }, true);
})();"""


def recursos() -> str:
    """Estilos y script (una vez por página, con el resto de recursos de Equipos)."""
    return f"<style id='en-part-css'>{CSS}</style><script>{JS}</script>"
