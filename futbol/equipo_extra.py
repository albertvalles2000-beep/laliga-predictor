"""Seis bloques nuevos de la ficha de equipo y de la página Equipos (20/12/2026, aprobados por el usuario):

1. «Lo que le queda»: el calendario que falta, con la fuerza de cada rival según dónde se juega (sus puntos por partido como
   local si juega en casa, como visitante si juega fuera), y una tabla de todos los equipos en Temporada (plegada).
2. «Contra los de arriba y los de abajo»: puntos por partido contra los rivales según el puesto que ocupan hoy
   (`puntos_por_tramo`, reutilizable por la previa).
3. «Momentos de la temporada»: mayor victoria, peor derrota, mejor racha, remontada, gol más tardío que dio puntos…
4. «Comparar dos equipos» en Equipos: el choque de escudos (25/12/2026, `tacto.py` y `tacto/choque.js`), con dos desplegables
   sincronizados y, plegadas debajo, todas las cifras lado a lado.
5. «A estas alturas»: la temporada pasada por número de partidos jugados (si estaba en la otra liga, con lo que llevaba allí).
6. «Con el entrenador nuevo»: el de ahora frente al anterior, esta temporada y en su club, solo si hubo cambio.

Todo se calcula desde `matches` (el mismo DataFrame del panel). Lo secundario va plegado con `<details class='pl-dd'>`.
Las clases llevan el prefijo `ee-`; los estilos y el script van en `recursos()` (una vez por página, con la primera ficha)."""
from __future__ import annotations

import html
import json
import math
import sqlite3
import urllib.parse

import numpy as np
import pandas as pd

from . import config
from . import nombres as N

e = html.escape


def _tslug(t: str) -> str:
    from .crests import tslug
    return tslug(t)


def _f(v, d=2) -> str:
    return f"{v:.{d}f}".replace(".", ",") if v == v and v is not None else "–"


def _pl(n: int, uno: str, varios: str) -> str:
    return f"{n} {uno if n == 1 else varios}"


def _pts(gf, ga) -> int:
    return 3 if gf > ga else (1 if gf == ga else 0)


# ---------------------------------------------------------------------------------------------------- contexto común
_C: dict = {}


def _orden(p: pd.DataFrame) -> tuple[list[str], dict]:
    """Clasificación de unos partidos jugados (mismo desempate que en todo el panel) y cifras por equipo."""
    st: dict = {}
    for r in p.itertuples():
        if r.fthg != r.fthg or r.ftag != r.ftag:
            continue
        for t, gf, ga, lado in ((r.home, r.fthg, r.ftag, "h"), (r.away, r.ftag, r.fthg, "a")):
            d = st.setdefault(t, {"pj": 0, "pts": 0, "gf": 0, "ga": 0, "h": [0, 0], "a": [0, 0]})
            k = _pts(gf, ga)
            d["pj"] += 1; d["pts"] += k; d["gf"] += int(gf); d["ga"] += int(ga)
            d[lado][0] += 1; d[lado][1] += k
    orden = sorted(st, key=lambda t: (-st[t]["pts"], -(st[t]["gf"] - st[t]["ga"]), -st[t]["gf"], t))
    return orden, st


def _ctx(matches: pd.DataFrame) -> dict:
    """Clasificación de hoy, calendario que queda y dificultad de cada equipo. Se calcula una vez por panel."""
    key = (id(matches), len(matches), int(matches.played.sum()))
    if _C.get("key") == key:
        return _C["v"]
    season = matches[matches.played].season.max()
    s = matches[matches.season == season]
    orden, st = _orden(s[s.played])
    equipos = sorted(set(s.home) | set(s.away))
    for t in equipos:
        st.setdefault(t, {"pj": 0, "pts": 0, "gf": 0, "ga": 0, "h": [0, 0], "a": [0, 0]})
    orden = orden + [t for t in equipos if t not in orden]
    pos = {t: i + 1 for i, t in enumerate(orden)}
    n_eq = len(equipos)

    def fuerza(rival: str, en_casa: bool) -> float:
        """Puntos por partido del rival en el campo donde le toca jugar (el suyo si recibe, el ajeno si visita)."""
        d = st[rival]
        pj, pt = d["h"] if en_casa else d["a"]
        if pj:
            return pt / pj
        return d["pts"] / d["pj"] if d["pj"] else 1.35

    quedan: dict[str, list] = {t: [] for t in equipos}
    for r in s[~s.played].sort_values(["date", "match_id"]).itertuples():
        quedan[r.home].append((r.away, True, r.match_id, r.date, fuerza(r.away, False)))   # el local recibe: el visitante juega fuera
        quedan[r.away].append((r.home, False, r.match_id, r.date, fuerza(r.home, True)))   # el visitante visita: el local juega en casa
    dif = {t: (float(np.mean([x[4] for x in v])) if v else float("nan")) for t, v in quedan.items()}
    con = sorted([t for t in equipos if dif[t] == dif[t]], key=lambda t: (-dif[t], pos[t]))
    rank = {t: i + 1 for i, t in enumerate(con)}
    v = {"season": season, "orden": orden, "st": st, "pos": pos, "n_eq": n_eq, "quedan": quedan, "dif": dif, "rank": rank,
         "n_dif": len(con), "equipos": equipos}
    _C.clear()
    _C.update(key=key, v=v)
    return v


# ---------------------------------------------------------------------------------------------------- 1 · lo que le queda
TOPE_ARRIBA = 8


def queda(team: str, matches: pd.DataFrame) -> dict | None:
    """Calendario que le falta: partidos, cuántos en casa, cuántos contra los ocho primeros de hoy, su dificultad (la media
    de los puntos por partido de cada rival donde le toca jugar), el puesto de dificultad y los próximos rivales."""
    c = _ctx(matches)
    q = c["quedan"].get(team) or []
    if not q:
        return None
    return {"n": len(q), "casa": sum(1 for x in q if x[1]),
            "top8": sum(1 for x in q if c["pos"].get(x[0], 99) <= TOPE_ARRIBA),
            "dif": c["dif"][team], "rank": c["rank"][team], "n_dif": c["n_dif"], "prox": q[:5]}


def _frase_dificultad(rank: int, n: int) -> str:
    if rank == 1:
        return "El calendario más duro de la liga"
    if rank == n:
        return "El calendario más fácil de la liga"
    if rank <= (n + 1) // 2:
        return f"El {rank}.º calendario más duro"
    return f"El {n - rank + 1}.º calendario más fácil"


def _href_partido(mid: str, fichas: set, riv: str, jugado: bool = False) -> str:
    from . import report as R
    sl = R.slug(mid)
    if jugado:
        return f"#{sl}-final" if f"{sl}-final" in fichas else f"#a/{urllib.parse.quote(mid)}"
    return f"#{sl}" if sl in fichas else (f"#{sl}-prox" if f"{sl}-prox" in fichas else f"#{_tslug(riv)}")


def queda_html(team: str, matches: pd.DataFrame, fichas: set) -> str:
    from . import crests
    from . import report as R
    q = queda(team, matches)
    if not q:
        return ""
    casillas = (f"<div class='ee-k3'><div><b>{q['n']}</b><small>partidos que quedan</small></div>"
                f"<div><b>{q['casa']}</b><small>en casa</small></div>"
                f"<div><b>{q['top8']}</b><small>contra los ocho primeros</small></div></div>")
    frase = (f"<p class='ee-ln'><b>{e(_frase_dificultad(q['rank'], q['n_dif']))}.</b> Sus rivales suman de media "
             f"{_f(q['dif'])} puntos por partido donde les toca jugar.</p>")
    filas = ""
    for riv, casa, mid, fecha, f_ in q["prox"]:
        filas += (f"<a class='ee-pr' href='{_href_partido(mid, fichas, riv)}'><span class='ee-pr-d'>{pd.Timestamp(fecha):%d/%m}</span>"
                  f"<span class='ee-pr-c' title='{'En casa' if casa else 'Fuera'}'>{R.ICO_CASA if casa else R.ICO_AVION}<i>{'C' if casa else 'F'}</i></span>"
                  f"<span class='ee-pr-n'>{crests.img(riv, 22)}<b>{e(N.corto(riv))}</b></span>"
                  f"<span class='ee-pr-f'>{_f(f_)} <small>puntos por partido {'fuera' if casa else 'en casa'}</small></span></a>")
    n5 = len(q["prox"])
    sub = "El próximo rival" if n5 == 1 else f"Los {N.letra9(str(n5))} próximos rivales"
    desp = (f"<details class='pl-dd'><summary>{sub}</summary><div class='ee-prs'>{filas}"
            f"<p class='note'>C es en casa y F, fuera. A la derecha, lo que suma ese rival por partido en el campo donde le toca jugar.</p></div></details>")
    return R._cap("", "Lo que le queda", casillas + frase + desp)


def tabla_calendario_html(matches: pd.DataFrame, fichas: set | None = None) -> str:
    """Todos los equipos de la liga ordenados por la dureza del calendario que les falta. Plegada, para Temporada."""
    from . import crests
    c = _ctx(matches)
    con = [t for t in c["equipos"] if c["quedan"][t]]
    if len(con) < 2:
        return ""
    con.sort(key=lambda t: c["rank"][t])
    mx = max(c["dif"][t] for t in con) or 1
    filas = ""
    for t in con:
        q = c["quedan"][t]
        w = 100 * c["dif"][t] / mx
        filas += (f"<tr><td class='n'>{c['rank'][t]}</td><td class='t'><a href='#{_tslug(t)}'>{crests.img(t, 20)}<b>{e(N.corto(t))}</b></a></td>"
                  f"<td>{c['pos'][t]}.º</td><td>{len(q)}</td><td>{sum(1 for x in q if x[1])}</td>"
                  f"<td>{sum(1 for x in q if c['pos'].get(x[0], 99) <= TOPE_ARRIBA)}</td>"
                  f"<td class='d'><span class='ee-bd'><i style='width:{w:.0f}%'></i></span><b>{_f(c['dif'][t])}</b></td></tr>")
    cuerpo = ("<div class='box ee-tc'><div class='ee-tc-w'><table class='ee-t'><thead><tr><th>#</th><th class='t'>Equipo</th><th>Hoy</th><th>Quedan</th><th>En casa</th>"
              f"<th>Ocho primeros</th><th class='d'>Rivales: puntos por partido</th></tr></thead><tbody>{filas}</tbody></table></div>"
              "<p class='note'>Del calendario más duro al más fácil. La dureza es la media de los puntos por partido de cada rival que le falta, "
              "contando los que suma como local si juega en su campo y como visitante si juega fuera. «Ocho primeros» son los de hoy.</p></div>")
    # B13 (20/12/2026): a la vista, el calendario más duro y el más fácil
    def _de(t):   # «del Osasuna», con el nombre pulsable
        d_, c_ = N.del_(t), N.corto(t)
        pre = d_[:-len(c_)] if d_.endswith(c_) else "de "
        return f"{e(pre)}<a class='tx-a' href='#{_tslug(t)}'>{e(c_)}</a>"
    res = f"<p class='pl-res'>El más duro, el {_de(con[0])} · el más fácil, el {_de(con[-1])}</p>"
    return (f"<section><div class='sub-h'><h2>El calendario que le queda a cada equipo</h2></div>{res}"
            f"<details class='pl-dd'><summary>Ver la tabla de calendarios</summary>{cuerpo}</details></section>")


# ---------------------------------------------------------------------------------------------------- 2 · arriba y abajo
def tramos_liga(n_eq: int | None = None) -> list[tuple[int, int]]:
    """Primera: 1.º-6.º, 7.º-14.º y 15.º-20.º. Segunda: 1.º-8.º, 9.º-15.º y 16.º-22.º."""
    if config.SEGUNDA:
        return [(1, 8), (9, 15), (16, n_eq or 22)]
    return [(1, 6), (7, 14), (15, n_eq or 20)]


def puntos_por_tramo(matches: pd.DataFrame, team: str, tramos: list[tuple[int, int]] | None = None) -> list[dict]:
    """Puntos por partido de `team` contra los rivales según el puesto que ocupan hoy en la tabla, esta temporada.

    Reutilizable (la previa la usa): devuelve una lista de dicts, uno por tramo, con `desde`, `hasta`, `pj`, `g`, `e`, `p`,
    `pts` y `ppp` (None si aún no jugó contra nadie de ese tramo)."""
    c = _ctx(matches)
    tr = tramos or tramos_liga(c["n_eq"])
    s = matches[(matches.season == c["season"]) & matches.played & ((matches.home == team) | (matches.away == team))]
    out = [{"desde": a, "hasta": b, "pj": 0, "g": 0, "e": 0, "p": 0, "pts": 0, "ppp": None} for a, b in tr]
    for r in s.itertuples():
        if r.fthg != r.fthg or r.ftag != r.ftag:
            continue
        casa = r.home == team
        riv = r.away if casa else r.home
        k = _pts(*((r.fthg, r.ftag) if casa else (r.ftag, r.fthg)))
        pr = c["pos"].get(riv)
        for d in out:
            if pr is not None and d["desde"] <= pr <= d["hasta"]:
                d["pj"] += 1; d["pts"] += k
                d["g" if k == 3 else "e" if k == 1 else "p"] += 1
                break
    for d in out:
        d["ppp"] = d["pts"] / d["pj"] if d["pj"] else None
    return out


def contra_html(team: str, matches: pd.DataFrame) -> str:
    from . import report as R
    tr = puntos_por_tramo(matches, team)
    if not any(d["pj"] for d in tr):
        return ""
    nom = ["Arriba", "En medio", "Abajo"]
    cas = ""
    for d, n in zip(tr, nom):
        det = (f"{d['g']} V · {d['e']} E · {d['p']} D" if d["pj"] else "sin partidos")
        cas += (f"<div class='ee-c3'><span class='ee-c3-l'>{n} <em>{d['desde']}.º-{d['hasta']}.º</em></span>"
                f"<b>{_f(d['ppp']) if d['pj'] else '–'}</b><small>puntos por partido</small>"
                f"<span class='ee-c3-n' title='{e(det)}'>{_pl(d['pj'], 'partido', 'partidos')}</span></div>")
    return R._cap("", "Contra los de arriba y los de abajo",
                  f"<div class='ee-k3 ee-k3p'>{cas}</div><p class='note'>Esta temporada, según el puesto que ocupa hoy cada rival. "
                  "Son pocos partidos por tramo: fíjate siempre en cuántos son.</p>")


# ---------------------------------------------------------------------------------------------------- 3 · momentos
def _goles() -> pd.DataFrame:
    if "goles" not in _C:
        try:
            from . import db
            _C["goles"] = db.load_table("pbp_goals")
        except Exception:
            _C["goles"] = pd.DataFrame(columns=["match_id", "minuto", "side", "propia"])
    return _C["goles"]


def _filas(team: str, matches: pd.DataFrame) -> list[dict]:
    c = _ctx(matches)
    s = matches[(matches.season == c["season"]) & matches.played & ((matches.home == team) | (matches.away == team))]
    s = s.sort_values(["date", "match_id"])
    G = _goles()
    G = G[G.match_id.isin(set(s.match_id))]
    por = {k: v.sort_values("minuto") for k, v in G.groupby("match_id")}
    R_ = []
    for r in s.itertuples():
        if r.fthg != r.fthg or r.ftag != r.ftag:
            continue
        casa = r.home == team
        gf, ga = (int(r.fthg), int(r.ftag)) if casa else (int(r.ftag), int(r.fthg))
        g = por.get(r.match_id)
        mios, suyos, peor = [], [], 0
        if g is not None and len(g) == r.fthg + r.ftag:      # solo si la narración cuadra con el marcador
            a = b = 0
            for q in g.itertuples():
                mio = (q.side == "home") == casa
                if mio:
                    a += 1; mios.append(float(q.minuto))
                else:
                    b += 1
                peor = min(peor, a - b)
        else:
            g = None
        R_.append({"j": int(r.matchday) if r.matchday == r.matchday else None, "date": pd.Timestamp(r.date), "rival": r.away if casa else r.home,
                   "casa": casa, "gf": gf, "ga": ga, "k": "G" if gf > ga else "E" if gf == ga else "P", "mid": r.match_id,
                   "peor": peor if g is not None else None, "mios": mios})
    return R_


def _racha(R_: list[dict], ok) -> tuple[int, int, int]:
    mejor, cur, ini = (0, 0, 0), 0, 0
    for i, r in enumerate(R_):
        if ok(r):
            if cur == 0:
                ini = i
            cur += 1
            if cur > mejor[0]:
                mejor = (cur, ini, i)
        else:
            cur = 0
    return mejor


def _may(t: str) -> str:
    return t[:1].upper() + t[1:]


def momentos(team: str, matches: pd.DataFrame) -> list[dict]:
    """Los momentos de la temporada de un equipo: lista de dicts (`et`, `r` partido, `txt`, `kind`), de seis o siete."""
    R_ = _filas(team, matches)
    if not R_:
        return []
    out: list[dict] = []
    usados: set = set()

    def add(et, r, txt, kind):
        # 21/12/2026: un partido sale una sola vez (el Rayo 2-1 era a la vez mayor victoria, mejor racha y remontada): si ya está, se unen
        for o in out:
            if o["r"]["mid"] == r["mid"]:
                o["ets"].append(et); o["txts"].append(txt); o["kinds"].append(kind)
                return
        out.append({"et": et, "ets": [et], "r": r, "txt": txt, "txts": [txt], "kind": kind, "kinds": [kind]}); usados.add(r["mid"])

    add("Primer partido", R_[0], "Así empezó la temporada.", "ini")
    gan = [r for r in R_ if r["k"] == "G"]
    if gan:
        r = max(gan, key=lambda x: (x["gf"] - x["ga"], x["gf"], x["date"]))
        add("Mayor victoria", r, N.letra9(f"Ganó por {r['gf'] - r['ga']} {'gol' if r['gf'] - r['ga'] == 1 else 'goles'} de diferencia."), "vic")
    per = [r for r in R_ if r["k"] == "P"]
    if per:
        r = min(per, key=lambda x: (x["gf"] - x["ga"], -x["ga"], x["date"]))
        add("Peor derrota", r, N.letra9(f"Perdió por {r['ga'] - r['gf']} {'gol' if r['ga'] - r['gf'] == 1 else 'goles'} de diferencia."), "der")
    # mejor racha: victorias seguidas (tres o más) o, si no, partidos sin perder (cuatro o más)
    nv, i0, i1 = _racha(R_, lambda r: r["k"] == "G")
    nu, u0, u1 = _racha(R_, lambda r: r["k"] != "P")
    if nv >= 3 or (nv >= 2 and nu < 4):
        tx = f"{_may(N.letra9(str(nv)))} victorias seguidas, de la jornada {R_[i0]['j']} a la {R_[i1]['j']}." if R_[i0]["j"] and R_[i1]["j"] else f"{_may(N.letra9(str(nv)))} victorias seguidas."
        add("Mejor racha", R_[i1], tx, "racha")
    elif nu >= 4:
        tx = f"{_may(N.letra9(str(nu)))} partidos sin perder, de la jornada {R_[u0]['j']} a la {R_[u1]['j']}." if R_[u0]["j"] and R_[u1]["j"] else f"{_may(N.letra9(str(nu)))} partidos sin perder."
        add("Mejor racha", R_[u1], tx, "racha")
    # remontada: ganar yendo por detrás (si no hay, un empate yendo por detrás)
    cb = [r for r in R_ if r["peor"] is not None and r["peor"] < 0 and r["k"] == "G"]
    et_cb = "Remontada"
    if not cb:
        cb = [r for r in R_ if r["peor"] is not None and r["peor"] <= -1 and r["k"] == "E"]
        et_cb = "Empate desde atrás"
    if cb:
        r = min(cb, key=lambda x: (x["peor"], -x["date"].toordinal()))
        d = -r["peor"]
        add(et_cb, r, N.letra9(f"Llegó a ir {d} {'gol' if d == 1 else 'goles'} por detrás y " + ("ganó." if r["k"] == "G" else "empató.")), "rem")
    # el gol más tardío que dio puntos: el último gol suyo del partido, si sin él habría sumado menos
    tard = None
    for r in R_:
        if not r["mios"]:
            continue
        m = max(r["mios"])
        if m >= 70 and _pts(r["gf"], r["ga"]) > _pts(r["gf"] - 1, r["ga"]) and (tard is None or m > tard[0]):
            tard = (m, r)
    if tard:
        m, r = tard
        mm = "90+" if m >= 90 else str(int(m) + 1)
        sin = _pts(r["gf"] - 1, r["ga"])
        add("Gol más tardío que dio puntos", r, f"Marcó en el minuto {mm} y pasó de {'perder' if sin == 0 else 'empatar'} a {'ganar' if r['k'] == 'G' else 'empatar'}.", "tarde")
    # el partido con más goles, si no es ninguno de los anteriores
    mg = max(R_, key=lambda x: (x["gf"] + x["ga"], x["date"]))
    if mg["gf"] + mg["ga"] >= 5 and mg["mid"] not in usados:
        add("Partido con más goles", mg, _may(N.letra9(f"{mg['gf'] + mg['ga']} goles entre los dos.")), "goles")
    for o in out:   # un partido, una tarjeta: «Mayor victoria, mejor racha y remontada»
        if len(o["ets"]) > 1:
            ets = [o["ets"][0]] + [x[:1].lower() + x[1:] for x in o["ets"][1:]]
            o["et"] = ", ".join(ets[:-1]) + " y " + ets[-1]
            o["txt"] = " ".join(o["txts"])
    return out


def _marcador(r: dict) -> str:
    return f"{r['gf']}-{r['ga']}"


def _donde(r: dict) -> str:
    riv = N.corto(r["rival"])
    return f"contra {N.el(r['rival'])}" if r["casa"] else f"en el campo {N.del_(r['rival'])}"


def momentos_html(team: str, matches: pd.DataFrame, fichas: set) -> str:
    from . import crests
    from . import report as R
    ms = momentos(team, matches)
    if sum(len(m["kinds"]) for m in ms) < 3:
        return ""
    por = {k: m for m in ms for k in m["kinds"]}
    partes = []
    if "vic" in por:
        r = por["vic"]["r"]
        partes.append(f"su mayor victoria, un {_marcador(r)} {_donde(r)}")
    if "der" in por:
        r = por["der"]["r"]
        partes.append(f"su peor derrota, un {_marcador(r)} {_donde(r)}")
    if "racha" in por:
        partes.append("su mejor racha, " + por["racha"]["txts"][por["racha"]["kinds"].index("racha")].split(",")[0].rstrip(".").lower())
    if len(partes) > 1:
        partes = partes[:-2] + [f"{partes[-2]}; y {partes[-1]}"] if len(partes) > 2 else [f"{partes[0]} y {partes[1]}"]
    res = ("Esta temporada: " + "; ".join(partes) + ".") if partes else "Los momentos que más han marcado su temporada."
    tarj = ""
    for m in ms:
        r = m["r"]
        href = _href_partido(r["mid"], fichas, r["rival"], True)
        f_ = pd.Timestamp(r["date"])
        meta = f"{'Jornada ' + str(r['j']) + ' · ' if r['j'] else ''}{f_:%d/%m} · {'en casa' if r['casa'] else 'fuera'}"
        tarj += (f"<a class='ee-mo' href='{href}'><small class='ee-mo-l'>{e(m['et'])}</small>"
                 f"<span class='ee-mo-m'><i class='ee-r {r['k']}'>{ {'G': 'V', 'E': 'E', 'P': 'D'}[r['k']] }</i><b>{_marcador(r)}</b>"
                 f"<span class='ee-mo-r'>{crests.img(r['rival'], 22)}<span>{e(_donde(r))}</span></span></span>"
                 f"<span class='ee-mo-t'>{e(m['txt'])}</span><small class='ee-mo-f'>{e(meta)}</small></a>")
    from .tema import pleg
    return (f"<section class='axc ee-mom'><header class='axc-h'><h3>Momentos de la temporada</h3></header><p class='ee-ln'>{e(res)}</p>"
            + pleg("Ver los momentos de la temporada", f"<div class='ee-mos'>{tarj}</div>"
                   "<p class='note'>Sacados de los resultados y del minuto de cada gol. Pulsa uno para ver el partido.</p>") + "</section>")


# ---------------------------------------------------------------------------------------------------- 5 · a estas alturas
def _otra_liga() -> pd.DataFrame:
    if "otra" not in _C:
        p = config.ROOT / "data" / ("futbol.db" if config.SEGUNDA else "segunda/futbol.db")
        try:
            con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
            try:
                df = pd.read_sql("SELECT match_id, season, matchday, date, home, away, played, fthg, ftag FROM matches", con)
            finally:
                con.close()
            df["date"] = pd.to_datetime(df["date"]); df["played"] = df["played"].astype(bool)
        except Exception:
            df = pd.DataFrame(columns=["match_id", "season", "matchday", "date", "home", "away", "played", "fthg", "ftag"])
        _C["otra"] = df
    return _C["otra"]


def _a_n_partidos(df: pd.DataFrame, season: str, team: str, n: int) -> dict | None:
    """Lo que llevaba `team` en `season` tras `n` partidos: puntos, goles y puesto en la tabla el día del partido n; y cómo acabó."""
    s = df[(df.season == season) & df.played]
    mt = s[(s.home == team) | (s.away == team)].sort_values(["date", "match_id"])
    if len(mt) < n or n < 1:
        return None
    corte = mt.iloc[n - 1].date
    pts = gf = ga = 0
    for r in mt.iloc[:n].itertuples():
        a, b = (r.fthg, r.ftag) if r.home == team else (r.ftag, r.fthg)
        pts += _pts(a, b); gf += int(a); ga += int(b)
    o1, _ = _orden(s[s.date <= corte])
    ofin, sfin = _orden(s)
    return {"pts": pts, "gf": gf, "ga": ga, "pos": o1.index(team) + 1 if team in o1 else None,
            "fin": ofin.index(team) + 1 if team in ofin else None, "pts_fin": sfin.get(team, {}).get("pts"), "n_eq": len(ofin),
            "completa": len(mt) >= (len(ofin) - 1) * 2 - 1}


def alturas(team: str, matches: pd.DataFrame) -> dict | None:
    c = _ctx(matches)
    st = c["st"].get(team)
    if not st or not st["pj"]:
        return None
    n = st["pj"]
    antes = sorted(x for x in matches.season.unique() if x < c["season"])
    if not antes:
        return None
    ant = antes[-1]
    liga = "Segunda" if config.SEGUNDA else "Primera"
    r = _a_n_partidos(matches, ant, team, n)
    otra = False
    if r is None:
        df = _otra_liga()
        if len(df) and ant in set(df.season):
            r = _a_n_partidos(df, ant, team, n)
            if r is not None:
                otra, liga = True, ("Primera" if config.SEGUNDA else "Segunda")
    if r is None:
        return None
    return {"n": n, "ahora": {"pts": st["pts"], "gf": st["gf"], "ga": st["ga"], "pos": c["pos"][team]}, "antes": r, "otra": otra,
            "liga_antes": liga, "temp": ant}


def alturas_html(team: str, matches: pd.DataFrame) -> str:
    from . import report as R
    a = alturas(team, matches)
    if not a:
        return ""
    x, y = a["ahora"], a["antes"]
    d = x["pts"] - y["pts"]
    fin = f"acabó {y['fin']}.º" if y["fin"] else ""
    if a["otra"]:
        ini = f"Hace un año estaba en {a['liga_antes']}: a estas alturas llevaba {_pl(y['pts'], 'punto', 'puntos')} allí"
        txt = f"{ini}" + (f" y {fin}" if fin else "") + (f" en {a['liga_antes']}" if fin else "") + f". Ahora lleva {_pl(x['pts'], 'punto', 'puntos')}."
    else:
        base = ("Lleva los mismos puntos que hace un año a estas alturas" if d == 0 else
                f"Lleva {_pl(abs(d), 'punto', 'puntos')} {'más' if d > 0 else 'menos'} que hace un año a estas alturas")
        txt = base + (f"; {fin}" if fin else "") + "."
    txt = N.letra9(txt)
    cab = f"{a['liga_antes']} {a['temp']}" if a["otra"] else f"Hace un año ({a['temp']})"
    fila = lambda lab, v1, v2: f"<tr><th>{lab}</th><td>{v1}</td><td>{v2}</td></tr>"
    tabla = ("<table class='ee-t ee-t2'><thead><tr><th></th><th>Ahora</th><th>" + e(cab) + "</th></tr></thead><tbody>"
             + fila("Partidos", a["n"], a["n"]) + fila("Puntos", x["pts"], y["pts"]) + fila("Goles a favor", x["gf"], y["gf"])
             + fila("Goles en contra", x["ga"], y["ga"]) + fila("Puesto", f"{x['pos']}.º", f"{y['pos']}.º" if y["pos"] else "–")
             + (fila("Cómo acabó", "", f"{y['fin']}.º con {y['pts_fin']} puntos") if y["fin"] else "") + "</tbody></table>")
    nota = (f"<p class='note'>Se compara por partidos jugados ({a['n']}), no por jornada. El puesto de entonces es el de la tabla el día de su partido número {a['n']}."
            + (f" Entonces jugaba en {e(a['liga_antes'])}: los puntos no se comparan de igual a igual." if a["otra"] else "") + "</p>")
    return R._cap("", "A estas alturas", f"<p class='ee-ln'>{e(txt)}</p><details class='pl-dd'><summary>Ver la comparación</summary>{tabla}{nota}</details>")


# ---------------------------------------------------------------------------------------------------- 6 · entrenador nuevo
def entrenador_cambio(team: str, matches: pd.DataFrame) -> dict | None:
    """Si el equipo cambió de entrenador esta temporada y se sabe el día: el de ahora frente al anterior, en este club y
    esta temporada. Un interino de un solo partido no cuenta para ninguno de los dos. `None` si no hay cambio o no se sabe cuándo."""
    from . import entrenadores
    from .equipos import _llegada
    c = _ctx(matches)
    d = entrenadores.cargar().get(team) or {}
    if not d.get("entrenador"):
        return None
    desde, prec = _llegada(team, d["entrenador"], d.get("desde"))
    if desde is None or prec != "dia":
        return None
    s = matches[(matches.season == c["season"]) & matches.played & ((matches.home == team) | (matches.away == team))].sort_values(["date", "match_id"])
    if s.empty or desde <= s.date.min():
        return None          # llegó antes de empezar la temporada (o el día del primer partido): no hay cambio que comparar

    def cifras(x: pd.DataFrame) -> dict:
        g = e_ = p = gf = ga = 0
        for r in x.itertuples():
            a, b = (r.fthg, r.ftag) if r.home == team else (r.ftag, r.fthg)
            k = _pts(a, b); gf += int(a); ga += int(b)
            g += k == 3; e_ += k == 1; p += k == 0
        n = len(x)
        return {"n": n, "g": int(g), "e": int(e_), "p": int(p), "gf": gf, "ga": ga, "ppp": (3 * g + e_) / n if n else None}
    hasta = desde                       # con fecha de salida del anterior, los partidos del interino no cuentan para nadie
    if d.get("antes_hasta"):
        try:
            hasta = min(desde, pd.Timestamp(d["antes_hasta"]) + pd.Timedelta(days=1))
        except Exception:
            pass
    ahora, antes = cifras(s[s.date >= desde]), cifras(s[s.date < hasta])
    if ahora["n"] < 2 or antes["n"] < 2:
        return None          # uno de los dos, con un partido o ninguno: interino de un partido o aún sin debutar
    ant = d.get("antes")
    if ant and any(o != team and (v or {}).get("entrenador") == ant for o, v in entrenadores.cargar().items()):
        ant = None           # Wikidata lo da aún en el club anterior y hoy entrena a otro: no se sabe quién era el de aquí (Las Palmas)
    return {"ahora": ahora, "antes": antes, "desde": desde, "nombre": d["entrenador"], "interino": bool(d.get("interino")),
            "anterior": ant}


def entrenador_html(team: str, matches: pd.DataFrame) -> str:
    from . import report as R
    from .equipos import nombre_entrenador, ent_id, _fecha_larga
    x = entrenador_cambio(team, matches)
    if not x:
        return ""
    nom = nombre_entrenador(x["nombre"])
    ant = nombre_entrenador(x["anterior"]) if x["anterior"] else ""

    def fila(quien: str, c: dict, etq: str) -> str:
        return (f"<tr><th>{quien}<small>{etq}</small></th><td>{c['n']}</td><td class='V'>{c['g']}</td><td class='E'>{c['e']}</td><td class='D'>{c['p']}</td>"
                f"<td><b>{_f(c['ppp'])}</b></td><td>{c['gf']}-{c['ga']}</td></tr>")
    f1 = fila(f"<a class='en-a' href='#{ent_id(team)}'><b>{e(nom)}</b></a>", x["ahora"],
              ("Interino, " if x["interino"] else "") + "desde el " + _fecha_larga(str(x["desde"].date())).replace(f" de {x['desde'].year}", ""))
    f2 = fila(f"<b>{e(ant) if ant else 'El anterior'}</b>", x["antes"], "hasta entonces")
    tabla = ("<table class='ee-t ee-te'><thead><tr><th></th><th>Partidos</th><th class='V'>V</th><th class='E'>E</th><th class='D'>D</th><th>Pts/partido</th><th>Goles</th></tr></thead>"
             f"<tbody>{f1}{f2}</tbody></table>")
    return (f"<section class='axc ee-ent'><header class='axc-h'><h3>Con el entrenador nuevo</h3></header>{tabla}"
            "<p class='note'>Los dos, en este club y esta temporada, solo en liga.</p></section>")


# ---------------------------------------------------------------------------------------------------- hooks de la ficha
def bloques(team: str, matches: pd.DataFrame, fichas: set) -> dict:
    """Lo que la ficha de equipo pega: `ent` (junto a la cabecera, donde el entrenador), `hist` («Sus entrenadores»), `alturas`, `queda`, `contra` y `momentos` (cada bloque suelto) y `tras` (los cuatro juntos)."""
    out = {"ent": "", "tras": "", "hist": ""}
    try:
        out["ent"] = entrenador_html(team, matches)
    except Exception as ex:
        print(f"[aviso] con el entrenador nuevo de {team}: {ex}")
    try:      # «Sus entrenadores» (entrenadores_historial.py, 20/12/2026)
        from . import entrenadores_historial as _eh
        out["hist"] = _eh.bloque_html(team, matches)
    except Exception as ex:
        print(f"[aviso] sus entrenadores de {team}: {ex}")
    # 21/12/2026 (P21): cada bloque por separado, para que la ficha de equipo los ponga en su orden; `tras` sigue siendo todos juntos
    tras = ""
    for k, f in (("alturas", lambda: alturas_html(team, matches)), ("queda", lambda: queda_html(team, matches, fichas)),
                 ("contra", lambda: contra_html(team, matches)), ("momentos", lambda: momentos_html(team, matches, fichas))):
        out[k] = ""
        try:
            out[k] = f()
            tras += out[k]
        except Exception as ex:
            print(f"[aviso] ficha de equipo extra de {team}: {ex}")
    out["tras"] = tras
    return out


# ---------------------------------------------------------------------------------------------------- 4 · comparador
def _datos_comparador(matches: pd.DataFrame, T: pd.DataFrame | None) -> dict:
    from . import crests
    c = _ctx(matches)
    s = matches[(matches.season == c["season"]) & matches.played].copy()
    Ts = T[T.season == c["season"]] if T is not None and len(T) else None
    D = {}
    for t in c["equipos"]:
        x = s[(s.home == t) | (s.away == t)]
        if x.empty:
            continue
        casa = (x.home == t).to_numpy()
        gf = np.where(casa, x.fthg, x.ftag).astype(float); ga = np.where(casa, x.ftag, x.fthg).astype(float)
        pts = np.where(gf > ga, 3, np.where(gf == ga, 1, 0))
        col = lambda h, a: np.where(casa, x[h], x[a]).astype(float)
        mean = lambda v: float(np.nanmean(v)) if np.isfinite(v).any() else None
        pc = pas = None
        if Ts is not None:
            tt = Ts[Ts.team == t]
            if len(tt):
                pc = float(tt.posesion.mean()) if tt.posesion.notna().any() else None
                pas = float(tt.pases.mean()) if tt.pases.notna().any() else None
        if pc is None and x.hposs.notna().any():
            pc = mean(np.where(casa, x.hposs, 100 - x.hposs))
        D[_tslug(t)] = {
            "n": N.corto(t), "h": f"#{_tslug(t)}", "e": crests.img(t, 26), "pos": c["pos"][t], "pj": int(len(x)), "pts": int(pts.sum()),
            "g": int((pts == 3).sum()), "em": int((pts == 1).sum()), "p": int((pts == 0).sum()), "gf": int(gf.sum()), "gc": int(ga.sum()),
            "cs": int((ga == 0).sum()), "tp": None if mean(col("hs", "as_")) is None else round(mean(col("hs", "as_")), 1), "am": int(np.nansum(col("hy", "ay"))), "ro": int(np.nansum(col("hr", "ar"))),
            "ph": int(pts[casa].sum()), "pa": int(pts[~casa].sum()),
            "pc": None if pc is None else round(pc, 1), "pas": None if pas is None else round(pas), "co": None if mean(col("hc", "ac")) is None else round(mean(col("hc", "ac")), 1)}
    return D


def comparador_html(matches: pd.DataFrame, T: pd.DataFrame | None = None, historial: pd.DataFrame | None = None,
                    en: str | None = None, ligaf: bool = False) -> str:
    """El choque de escudos. `historial`: los partidos donde buscar la última vez que se vieron (por defecto, `matches`);
    `en`: cómo se llama la competición en esa frase."""
    from . import tacto
    D = _datos_comparador(matches, T)
    if len(D) < 2:
        return ""
    c = _ctx(matches)
    equipos = [t for t in c["orden"] if _tslug(t) in D]
    orden = [_tslug(t) for t in equipos]
    ops = "".join(f"<option value='{k}'>{e(D[k]['n'])}</option>" for k in sorted(orden, key=lambda k: D[k]["n"]))
    H = matches if historial is None else historial
    H = H[H.played.astype(bool) & H.home.isin(equipos) & H.away.isin(equipos)].sort_values("date")
    uc = {}
    for r in H.itertuples():      # el último de cada pareja: gana el más reciente
        a, b = _tslug(r.home), _tslug(r.away)
        uc["|".join(sorted((a, b)))] = [f"{pd.Timestamp(r.date):%Y-%m-%d}", a, b, int(r.fthg), int(r.ftag)]
    img = tacto.escudos(equipos, ligaf)
    datos = tacto.datos({"d": D, "o": orden, "img": {_tslug(t): img[t] for t in equipos}, "uc": uc,
                         "en": en or ("en Segunda" if config.SEGUNDA else "en Primera")})
    return (f"<section class='ee-cmp-w'><div class='sub-h'><h2>Comparar dos equipos</h2></div>"
            f"<style>{tacto.CSS_BASE}{tacto.CSS_CHOQUE}</style><div class='ee-cmp'>"
            f"<div class='ee-pk'><select class='ee-sa' aria-label='Primer equipo'>{ops}</select><span>VS</span><select class='ee-sb' aria-label='Segundo equipo'>{ops}</select></div>"
            f"<div class='tc tc-c' data-tacto='choque'><canvas role='img' aria-label='Escudos de los equipos: suelta uno encima de otro para compararlos. Con teclado, usa los dos desplegables.'></canvas>"
            "<div class='tc-cab'><p class='tc-h'>Haz que choquen</p><p>Suelta un escudo encima de otro. También puedes lanzarlos.</p></div>"
            "<span class='tc-no' aria-hidden='true'></span>"
            "<div class='tc-du' aria-live='polite'><span class='tc-nn tc-n1'><a></a></span><span class='tc-nn tc-n2'><a></a></span><div class='tc-ta'></div><p class='tc-uv'></p></div>"
            "<div class='tc-pb'><button type='button' class='tc-b tc-ot'>Elegir otros</button><button type='button' class='tc-b tc-az'>Dos al azar</button></div>"
            f"{datos}</div>"
            "<details class='pl-dd ee-all'><summary>Todas las cifras</summary><div class='pl-in ee-cmp-in'><div class='ee-vh'></div><div class='ee-vs'></div>"
            "<p class='note'>Liga de esta temporada. La cifra mejor de cada fila va subrayada en ámbar; en goles en contra, amarillas, rojas y derrotas, menos es mejor.</p>"
            f"</div></details></div>{tacto.CARGADOR}</section>")


# ---------------------------------------------------------------------------------------------------- estilos y script
CSS = """
.ee-k3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; margin-bottom: 10px; }
.ee-k3 > div { display: grid; gap: 3px; align-content: start; padding: 11px 12px 12px; background: var(--surface-2, #f1f4f8); min-width: 0; }
.ee-k3 b { font: 400 32px/1 var(--titular, "Anton", sans-serif); color: #12263a; }
.ee-k3 small { font: 700 11px/1.2 var(--display, sans-serif); letter-spacing: .06em; text-transform: uppercase; color: var(--muted, #5a6673); }
.ee-c3-l { font: 700 11px/1.2 var(--display, sans-serif); letter-spacing: .06em; text-transform: uppercase; color: #12263a; box-shadow: inset 0 -3px 0 #f0b23e; justify-self: start; padding-bottom: 2px; }
.ee-c3-l em { font-style: normal; color: var(--muted, #5a6673); letter-spacing: .02em; }
@media (max-width: 600px) { .ee-c3-l em { display: block; } }   /* «En medio 7.º-14.º» a la altura de las otras dos */
.ee-c3-n { font: 600 12.5px var(--display, sans-serif); color: #12263a; margin-top: 2px; }
.ee-ln { margin: 0 0 6px; font: 500 14px/1.45 var(--body, sans-serif); color: #14202b; text-align: justify; }   /* la letra de los resúmenes de al lado (21/12/2026) */
.ee-ln b { color: #12263a; }
.ee-prs { display: grid; gap: 4px; }
.ee-pr { display: grid; grid-template-columns: 44px 42px minmax(0, 1fr) auto; gap: 10px; align-items: center; padding: 8px 10px; background: var(--surface-2, #f1f4f8);
  color: #12263a; text-decoration: none; transition: background-color .15s, transform .15s; }
.ee-pr:hover { background: #e6edf5; transform: translateX(2px); }
.ee-pr-d { font: 700 12px var(--display, sans-serif); color: var(--muted, #5a6673); }
.ee-pr-c { display: inline-flex; align-items: center; gap: 4px; font: 700 12px var(--display, sans-serif); } .ee-pr-c .ico { width: 13px; height: 13px; fill: currentColor; } .ee-pr-c i { font-style: normal; }
.ee-pr-n { display: flex; align-items: center; gap: 8px; min-width: 0; } .ee-pr-n b { font: 600 14px var(--display, sans-serif); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ee-pr-f { font: 400 17px var(--titular, "Anton", sans-serif); white-space: nowrap; } .ee-pr-f small { font: 600 11px var(--display, sans-serif); color: var(--muted, #5a6673); }
.ee-t { width: 100%; border-collapse: collapse; font: 500 13.5px var(--display, sans-serif); font-variant-numeric: tabular-nums; }
.ee-t thead th { background: #12263a; color: #fff; font: 700 11px var(--display, sans-serif); letter-spacing: .06em; text-transform: uppercase; padding: 9px 8px; text-align: right; white-space: nowrap; }
.ee-t th.t, .ee-t td.t { text-align: left; } .ee-t td { padding: 8px; text-align: right; border-bottom: 1px solid #e3e9ef; }
.ee-t td.n { text-align: center; width: 34px; color: var(--muted, #5a6673); } .ee-t td.t a { display: inline-flex; align-items: center; gap: 8px; color: #12263a; text-decoration: none; }
.ee-t td.t a:hover b { background: rgba(18,38,58,.09); } .ee-t td.d { display: flex; align-items: center; justify-content: flex-end; gap: 10px; border-bottom: 1px solid #e3e9ef; }
.ee-t td.d b { font: 400 17px var(--titular, "Anton", sans-serif); min-width: 40px; text-align: right; }
.ee-bd { width: 90px; height: 8px; background: #eef2f6; display: inline-block; } .ee-bd i { display: block; height: 100%; background: #12263a; box-shadow: inset 0 -2px 0 #f0b23e; }
.ee-tc-w { overflow-x: auto; margin-bottom: 8px; }
.ee-tc > p.note { margin: 0; padding: 6px 18px 16px; }   /* el pie, con aire respecto a los bordes de la caja (21/12/2026) */
.ee-t2 th:first-child { background: transparent; } .ee-t2 tbody th { text-align: left; font-weight: 600; padding: 8px; border-bottom: 1px solid #e3e9ef; color: #12263a; }
.ee-t2 td { font: 400 17px var(--titular, "Anton", sans-serif); }
@media (max-width: 480px) { html body .ee-t2 :is(th, td) { white-space: normal; } .ee-t2 thead th { letter-spacing: .03em; } .ee-t2 td, .ee-t2 tbody th { padding: 8px 6px; } }
.ee-te tbody th { text-align: left; padding: 9px 8px; border-bottom: 1px solid #e3e9ef; font-weight: 600; color: #12263a; } .ee-te tbody th small { display: block; font: 500 11.5px var(--display, sans-serif); color: var(--muted, #5a6673); }
.ee-te thead th:first-child { background: transparent; } .ee-te td { font: 400 17px var(--titular, "Anton", sans-serif); }
.ee-te .V { color: #2e7d4f; } .ee-te .E { color: #5d6975; } .ee-te .D { color: #b3362b; } .ee-te thead th.V, .ee-te thead th.E, .ee-te thead th.D { color: #fff; }
@media (max-width: 560px) { .ee-te thead th { padding: 8px 4px; font-size: 10px; letter-spacing: .02em; } .ee-te td { padding: 8px 4px; font-size: 15px; } .ee-te tbody th { padding: 8px 4px; font-size: 12.5px; } .ee-te th:nth-child(6) { white-space: normal; } }
.ee-ent { overflow-x: auto; } .ee-ent { padding-bottom: 12px; } .ee-ent .note { margin-top: 8px; } .ee-ent > .ee-te { margin-top: 2px; }
.ee-mos { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 250px), 1fr)); gap: 10px; }
.ee-mo { display: grid; gap: 7px; align-content: start; padding: 12px 13px; background: #fff; box-shadow: 0 1px 2px rgba(18,38,58,.14), 0 8px 18px -14px rgba(18,38,58,.5); color: #12263a; text-decoration: none; transition: transform .15s, box-shadow .15s; }
.ee-mo:hover { transform: translateY(-3px); box-shadow: 0 10px 20px -12px rgba(18,38,58,.6); }
.ee-mo-l { font: 700 11px var(--display, sans-serif); letter-spacing: .08em; text-transform: uppercase; color: #12263a; box-shadow: inset 0 -3px 0 #f0b23e; justify-self: start; padding-bottom: 2px; }
.ee-mo-m { display: flex; align-items: center; gap: 9px; flex-wrap: wrap; } .ee-mo-m b { font: 400 30px/1 var(--titular, "Anton", sans-serif); }
.ee-mo-r { display: inline-flex; align-items: center; gap: 6px; font: 600 13px var(--display, sans-serif); min-width: 0; }
.ee-r { font: 400 14px/1 var(--titular, "Anton", sans-serif); font-style: normal; color: #fff; width: 22px; height: 22px; display: inline-grid; place-items: center; }
.ee-r.G { background: #2e7d4f; } .ee-r.E { background: #5d6975; } .ee-r.P { background: #b3362b; }
.ee-mo-t { font: 500 13.5px/1.4 var(--display, sans-serif); color: #14202b; } .ee-mo-f { font: 600 11.5px var(--display, sans-serif); color: var(--muted, #5a6673); }
.ee-mom { padding-bottom: 14px; }
.ee-cmp-w { margin-top: 22px; } .ee-cmp { display: grid; gap: 12px; } .ee-cmp-in { display: grid; gap: 12px; padding: 14px; background: #fff; box-shadow: 0 1px 2px rgba(18,38,58,.14), 0 8px 18px -14px rgba(18,38,58,.5); }
.ee-pk { display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); gap: 10px; align-items: center; }
.ee-pk > span { font: 400 20px var(--titular, var(--display)); color: #12263a; box-shadow: inset 0 -3px 0 #f0b23e; padding: 0 2px; }
.ee-pk select { width: 100%; min-width: 0; }
.ee-vh { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.ee-vh > div { display: flex; align-items: center; gap: 8px; font: 600 14px var(--display); min-width: 0; } .ee-vh > div:last-child { justify-content: flex-end; text-align: right; }
.ee-vh a { color: inherit; text-decoration: none; border-radius: 3px; transition: background-color .15s, box-shadow .15s; } .ee-vh a:hover { background: rgba(18,38,58,.09); box-shadow: 0 0 0 3px rgba(18,38,58,.09); }
.ee-vh small { display: block; font: 600 11.5px var(--display); color: var(--muted, #5a6673); }
.ee-vs { display: grid; gap: 8px; }
.ee-vr { display: grid; grid-template-columns: 56px minmax(0, 1fr) 108px minmax(0, 1fr) 56px; gap: 8px; align-items: center; }
.ee-vr b { font: 400 19px var(--titular, var(--display)); color: #12263a; font-weight: 400; white-space: nowrap; } .ee-vr b.l { text-align: right; }
.ee-vr b.gana { box-shadow: inset 0 -3px 0 #f0b23e; }
.ee-vr small { font: 700 10.5px var(--display); letter-spacing: .06em; text-transform: uppercase; color: var(--muted, #5a6673); text-align: center; }
.ee-vr .tr { height: 14px; position: relative; background: #eef2f6; overflow: hidden; } .ee-vr .tr u { position: absolute; top: 0; bottom: 0; width: 0; transition: width .6s cubic-bezier(.3,.8,.3,1); }
.ee-vr .tr.l u { left: 0; background: #12263a; } .ee-vr .tr.r u { right: 0; background: #f0b23e; }
.ee-vr .tr.l::before, .ee-vr .tr.r::before { content: ""; position: absolute; top: 0; bottom: 0; width: 2px; z-index: 1; } .ee-vr .tr.l::before { left: 0; background: #12263a; } .ee-vr .tr.r::before { right: 0; background: #f0b23e; }
@media (max-width: 560px) { .ee-vr { grid-template-columns: 44px minmax(0, 1fr) 80px minmax(0, 1fr) 44px; gap: 5px; } .ee-vr b { font-size: 16px; } .ee-vr small { font-size: 9.5px; letter-spacing: .02em; }
  .ee-vh > div { font-size: 12.5px; } .ee-k3 b { font-size: 26px; } .ee-k3 > div { padding: 10px 9px 11px; } .ee-k3 small { font-size: 10px; letter-spacing: .03em; }
  .ee-pr { grid-template-columns: 38px 38px minmax(0, 1fr) auto; gap: 7px; padding: 8px; } .ee-pr-f small { display: none; } .ee-pk { gap: 6px; } }
@media (prefers-reduced-motion: reduce) { .ee-vr .tr u, .ee-mo, .ee-pr { transition: none; } }
"""

JS = r"""(() => {
  if (window.EeCmp) return;
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const FILAS = [["Puntos", "pts"], ["Victorias", "g"], ["Empates", "em"], ["Derrotas", "p", 1], ["Goles a favor", "gf"], ["Goles en contra", "gc", 1],
    ["Porterías a cero", "cs"], ["Amarillas", "am", 1], ["Rojas", "ro", 1], ["Puntos en casa", "ph"], ["Puntos fuera", "pa"],
    ["Posesión", "pc", 0, v => v.toFixed(1).replace(".", ",") + " %"], ["Pases por partido", "pas", 0, v => String(v).replace(/\B(?=(\d{3})+(?!\d))/g, ".")],
    ["Córners por partido", "co", 0, v => v.toFixed(1).replace(".", ",")]];
  const NEUTRO = new Set(["em", "pc", "pas", "co"]);
  function pinta(w) {
    const j = w.querySelector(".tc-d"); if (!j) return;
    const S = w._ee || (w._ee = JSON.parse(j.textContent)), D = S.d;
    const A = w.querySelector(".ee-sa"), B = w.querySelector(".ee-sb");
    if (!w._ini) { w._ini = 1; A.value = S.o[0]; B.value = S.o[1] || S.o[0]; }
    const a = D[A.value], b = D[B.value]; if (!a || !b) return;
    const cab = (x, der) => `<div>${der ? "" : x.e}<span><a href="${esc(x.h)}"><b>${esc(x.n)}</b></a><small>${x.pos}.º · ${x.pj} partidos</small></span>${der ? x.e : ""}</div>`;
    w.querySelector(".ee-vh").innerHTML = cab(a, 0) + cab(b, 1);
    const box = w.querySelector(".ee-vs");
    box.innerHTML = FILAS.filter(([, k]) => a[k] != null && b[k] != null).map(([n, k, menos, fm]) => {
      const x = a[k], y = b[k], f = v => v == null ? "–" : (fm ? fm(v) : v), ok = x != null && y != null && x !== y && !NEUTRO.has(k);
      const mx = Math.max(x || 0, y || 0) || 1, gx = ok && (menos ? x < y : x > y), gy = ok && (menos ? y < x : y > x);
      return `<div class="ee-vr"><b class="l${gx ? " gana" : ""}">${f(x)}</b><span class="tr l"><u data-w="${x == null ? 0 : (100 * x / mx).toFixed(1)}"></u></span><small>${n}</small>` +
             `<span class="tr r"><u data-w="${y == null ? 0 : (100 * y / mx).toFixed(1)}"></u></span><b class="${gy ? "gana" : ""}">${f(y)}</b></div>`;
    }).join("");
    requestAnimationFrame(() => requestAnimationFrame(() => box.querySelectorAll("u").forEach(u => { u.style.width = u.dataset.w + "%"; })));
  }
  window.EeCmp = {pinta};
  document.addEventListener("change", ev => { const w = ev.target.closest && ev.target.closest(".ee-cmp"); if (w && ev.target.matches("select")) pinta(w); });
  document.addEventListener("toggle", ev => { const d = ev.target; if (d.classList && d.classList.contains("ee-all") && d.open) pinta(d.closest(".ee-cmp")); }, true);
})();"""


def recursos() -> str:
    """Estilos y script de estos bloques (una vez por página; el script se guarda de duplicarse)."""
    return f"<style id='ee-css'>{CSS}</style><script>{JS}</script>"
