"""«Goles evitados» de los porteros (idea aprobada el 20/12/2026, solo Primera, que es donde hay narración jugada a jugada).

Cada tiro a puerta vale lo que suele entrar un remate así: se aprende con todos los tiros a puerta de Primera desde 2015-16 según
la zona, la parte del cuerpo, el tipo de pase y la jugada (`lectura.fit_xg`, que contrae por niveles las combinaciones raras). Los
penaltis van aparte, con su tasa histórica. Todo se ajusta con un único factor a lo que entra esta temporada, para que el portero
medio salga en cero. Los goles en propia no cuentan (no son tiros de nadie a puerta) y solo entran los porteros con 540 minutos o más.

    goles evitados = goles que le entrarían a un portero medio con esos tiros − goles que ha encajado

Un tiro se le apunta al portero que estaba en el campo en ese minuto (si hubo cambio de portero, al que salió hasta que se fue y
al otro después). Sin la palabra «xG» en lo público: «goles esperados» y «le entrarían a un portero medio».

API
  calcular(db_path=None, season=None) -> list[dict] | None   porteros ordenados de más a menos evitados (None si no hay datos)
  jugadores(out, db_path, season)     -> int                 añade out[pid]["ge"] = [evitados, puesto, de cuántos, esperados, encajados]
  bloque_html(matches)                -> str                 la sección «Goles evitados» de Estadísticas (vacía si no hay datos)
  CSS                                                        estilos del bloque (clases «ge-»)
"""
from __future__ import annotations

import html
import sqlite3

import numpy as np
import pandas as pd

from . import config, nombres

e = html.escape
MIN_MINUTOS = 540
_CACHE: dict = {}


# ----------------------------------------------------------------------------- cálculo
def _pid(x) -> str:
    try:
        return str(int(float(x)))
    except (TypeError, ValueError):
        return str(x)


def _ro(db_path):
    return sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)


def calcular(db_path=None, season: str | None = None) -> list | None:
    """Los porteros de la temporada con 540 minutos o más, del que más goles evita al que más encaja de más.
    Cada uno: pid, portero, team, a_puerta, xg (esperados), goles (encajados), evit, min, pj. None si no hay narración con tiros a puerta."""
    from . import lectura
    db_path = db_path or config.DB_PATH
    c = _ro(db_path)
    try:
        if season is None:
            season = c.execute("select max(season) from matches where played=1").fetchone()[0]
        key = (str(db_path), season)
        if key in _CACHE:
            return _CACHE[key]
        Sall = pd.read_sql("select * from pbp_shots", c)
        if int(Sall.resultado.isin(["puerta"]).sum()) < 1000:       # Segunda solo trae los goles: no hay con qué calcular
            _CACHE[key] = None
            return None
        Son = Sall[Sall.resultado.isin(["puerta", "gol"])].copy()
        S = Son[Son.season == season].copy()
        if S.empty:
            _CACHE[key] = None
            return None
        S["gol"] = (S.resultado == "gol").astype(int)
        M = lectura.fit_xg(Son)
        pen = Son[Son.situacion == "penalti"]
        pen_on = float((pen.resultado == "gol").mean()) if len(pen) else 0.78
        S["xg"] = [pen_on if si == "penalti" else M["t3"].get((z, cu, a, si), M["t2"].get((z, cu), M["t1"].get(z, M["glob"])))
                   for z, cu, a, si in zip(S.zona, S.cuerpo, S.asistencia, S.situacion)]
        S["xg"] *= float(S.gol.sum() / S.xg.sum())                   # al nivel de esta temporada: el portero medio, en cero
        S["rside"] = np.where(S.side == "home", "away", "home")       # tira el local: el portero es el visitante

        ps = pd.read_sql("select ps.match_id, ps.player_id, ps.player, ps.team, ps.side, ps.pos, ps.starter, ps.minutes "
                         "from player_stats ps join matches m using(match_id) where m.season=?", c, params=(season,))
        gks = set(ps[ps.pos == "G"].player_id)
        K = ps[ps.player_id.isin(gks) & (ps.minutes.fillna(0) > 0)]
        asign = []
        for (mid, side), d in S.groupby(["match_id", "rside"]):
            k = K[(K.match_id == mid) & (K.side == side)]
            if len(k) == 0:
                continue
            if len(k) == 1:
                w = k.iloc[0]
                asign.extend((w.player_id, w.player, w.team, x.xg, x.gol) for x in d.itertuples())
                continue
            st = k[k.starter == 1]
            st = st.iloc[0] if len(st) else k.iloc[0]
            su = k[k.player_id != st.player_id].iloc[0]
            for x in d.itertuples():
                w = st if x.minuto <= st.minutes else su
                asign.append((w.player_id, w.player, w.team, x.xg, x.gol))
        if not asign:
            _CACHE[key] = None
            return None
        A = pd.DataFrame(asign, columns=["pid", "portero", "team", "xg", "gol"])
        R = A.groupby("pid").agg(portero=("portero", "last"), team=("team", "last"), a_puerta=("xg", "size"), xg=("xg", "sum"), goles=("gol", "sum"))
        mins, pj = K.groupby("player_id").minutes.sum(), K.groupby("player_id").match_id.nunique()
        R["min"], R["pj"] = R.index.map(mins), R.index.map(pj)
        R["evit"] = R.xg - R.goles
        R = R[R["min"] >= MIN_MINUTOS].sort_values(["evit", "min"], ascending=[False, False])
        out = [{"pid": _pid(i), "portero": x.portero, "team": x.team,
                "a_puerta": int(x.a_puerta), "xg": float(x.xg), "goles": int(x.goles), "evit": float(x.evit),
                "min": int(x["min"]), "pj": int(x.pj)} for i, x in R.iterrows()]
        _CACHE[key] = out or None
        return _CACHE[key]
    finally:
        c.close()


def jugadores(out: dict, db_path, season: str) -> int:
    """Añade «ge» a la ficha de cada portero con 540 minutos o más: [evitados, puesto, de cuántos, esperados, encajados]."""
    try:
        G = calcular(db_path, season)
    except Exception as ex:
        print(f"[aviso] goles evitados: {ex}")
        return 0
    if not G:
        return 0
    n = 0
    for i, g in enumerate(G, 1):
        if g["pid"] in out:
            out[g["pid"]]["ge"] = [round(g["evit"], 2), i, len(G), round(g["xg"], 2), g["goles"]]
            n += 1
    return n


# ----------------------------------------------------------------------------- Estadísticas
def _coma(v, d=1, signo=False) -> str:
    s = f"{abs(v):.{d}f}".replace(".", ",")
    if signo:
        return ("+" if v > 0.04999 else "−" if v < -0.04999 else "") + s
    return ("−" if v < 0 else "") + s


def _fila(i, g, puesto) -> str:
    from . import crests
    from .temporada_extra import _jug
    cl = "pos" if g["evit"] > 0 else "neg"
    return (f"<div class='ge-r'><span class='ge-pos'>{puesto}.º</span>{crests.img(g['team'], 24)}"
            f"<span class='ge-nm'>{_jug(g['pid'], g['portero'])}<small>{e(nombres.corto(g['team']))} · encajó {g['goles']} con {_coma(g['xg'])} esperados</small></span>"
            f"<em class='{cl}'>{_coma(g['evit'], 1, True)}</em></div>")


def bloque_html(matches: pd.DataFrame, cuerpo: bool = False) -> str:
    """La sección «Goles evitados» de Estadísticas: a la vista los tres que más evitan y los tres que más encajan de más; la tabla entera, plegada."""
    if config.SEGUNDA:
        return ""
    try:
        season = str(matches[matches.played].season.max())
        G = calcular(config.DB_PATH, season)
    except Exception as ex:
        print(f"[aviso] goles evitados: {ex}")
        return ""
    if not G or len(G) < 6:
        return ""
    from . import crests
    from .temporada_extra import _jug
    n = len(G)
    mejores = [(i, g) for i, g in enumerate(G[:3], 1) if g["evit"] > 0]
    peores = [(n - j, g) for j, g in enumerate(reversed(G[-3:])) if g["evit"] < 0]
    col = lambda t, u, fs, cl: (f"<div class='box ldr ge-col {cl}'><h4>{t}<span>{u}</span></h4>{''.join(_fila(i, g, i) for i, g in fs)}</div>" if fs else "")
    filas = "".join(
        f"<tr><td class='rk'>{i}</td><td class='l'><span class='ge-pn'>{crests.img(g['team'], 22)}<span>{_jug(g['pid'], g['portero'])}"
        f"<small>{e(nombres.corto(g['team']))}</small></span></span></td><td>{g['a_puerta']}</td><td>{_coma(g['xg'])}</td><td>{g['goles']}</td>"
        f"<td class='ge-ev {'pos' if g['evit'] > 0 else 'neg'}'><b>{_coma(g['evit'], 1, True)}</b></td></tr>" for i, g in enumerate(G, 1))
    tabla = (f"<div class='tblw'><table class='ge-t'><thead><tr><th>#</th><th class='l'>Portero</th><th title='Tiros que fueron a portería'>A puerta</th>"
             f"<th title='Goles que le entrarían a un portero medio con esos tiros'>Esperados</th><th>Encajados</th><th>Evitados</th></tr></thead>"
             f"<tbody>{filas}</tbody></table></div>")
    _t = "" if cuerpo else "<section class='panel st-sec' id='est-evitados'><h2>Goles evitados</h2>"   # 21/12/2026: con `cuerpo`, la segunda vista de Porteros
    return (f"{_t}"
            f"<p class='note'>Cuántos goles ha parado cada portero de más (o de menos) frente a los que le entrarían a un portero medio con los mismos tiros a puerta.</p>"
            f"<div class='ge-duo'>{col('Los que más evitan', 'goles', mejores, 'ge-up')}{col('Los que más encajan de más', 'goles', peores, 'ge-dn')}</div>"
            f"<details class='pl-dd'><summary>Ver los {n} porteros</summary>{tabla}</details>"
            f"<p class='note ge-ap'>Es una aproximación: cuenta de dónde, con qué y cómo llegó cada tiro a puerta, pero no a qué lado fue ni cómo estaba colocado el portero. "
            + ("</p>" if cuerpo else f"Entran los porteros con {MIN_MINUTOS} minutos o más.</p></section>"))


CSS = """
/* Goles evitados (20/12/2026) */
.ge-duo { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.ge-duo .ldr { margin: 0; }
.ge-duo .ldr h4 span { margin-left: 8px; }
.ge-r { display: grid; grid-template-columns: 38px 24px minmax(0, 1fr) auto; gap: 10px; align-items: center; padding: 10px 14px; border-top: 1px solid #edf0f3; }
.ge-pos { justify-self: start; background: #f0b23e; color: #12263a; font: 700 11.5px/1 var(--display); letter-spacing: .04em; padding: 5px 6px; text-align: center; min-width: 30px; box-sizing: border-box; }
.ge-nm { min-width: 0; display: grid; gap: 1px; }
.ge-nm a.pl { font: 700 14.5px/1.2 var(--display); }
.ge-nm small { font: 500 12px var(--display); color: var(--muted); }
.ge-r em { font: 400 26px/1 var(--titular, "Anton", sans-serif); font-style: normal; text-align: right; font-variant-numeric: tabular-nums; }
.ge-r em.pos { color: #1e6d38; } .ge-r em.neg { color: #a52a21; }
.ge-up { box-shadow: var(--sh, 0 1px 3px rgba(18,38,58,.12)), inset 4px 0 0 #1e7a3c; } .ge-dn { box-shadow: var(--sh, 0 1px 3px rgba(18,38,58,.12)), inset 4px 0 0 #c62828; }
table.ge-t td, table.ge-t th { text-align: right; font-variant-numeric: tabular-nums; } table.ge-t td.l, table.ge-t th.l { text-align: left; }
table.ge-t { width: 100%; } .ge-pn { display: flex; align-items: center; gap: 8px; min-width: 130px; } .ge-pn > span { display: grid; gap: 1px; text-align: left; }
.ge-pn a.pl { white-space: nowrap; } .ge-pn small { font: 500 12px var(--display); color: var(--muted); }
table.ge-t td.rk { text-align: center; color: var(--muted); width: 34px; }
table.ge-t td.pos b { color: #1e6d38; } table.ge-t td.neg b { color: #a52a21; }
.ge-ap { margin-top: 12px; }
@media (max-width: 760px) { table.ge-t :is(th, td):nth-child(3) { display: none; } table.ge-t th, table.ge-t td { padding-inline: 6px; } .ge-duo { grid-template-columns: 1fr; } .ge-r { padding: 9px 12px; } }
"""
