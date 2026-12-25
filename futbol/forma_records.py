"""«En forma» y «Récords de la temporada» en Estadísticas (ideas aprobadas el 20/12/2026, Primera y Segunda).

- **En forma**: la media de la nota de cada jugador (`report.notas_partido`, de 4 a 10) en sus cinco últimos partidos con 30 minutos o
  más. Entran los que jugaron (30 minutos o más) alguno de los dos últimos partidos de su equipo. El primero va en grande, como el líder
  del Pichichi; del segundo al quinto, en filas finas con sus cinco notas en casillas pequeñas; del sexto al décimo, plegados.
  No va a la Portada.
- **Récords**: nueve tarjetas pequeñas, cada una con su partido (o su equipo, en las rachas). Cuatro a la vista y el resto plegado.
  Cada récord sale solo si hay dato: la narración de Segunda trae solo goles, así que allí valen los que no la necesitan.

API
  forma_html(matches)    -> str   la sección «En forma» (vacía si no hay notas)
  records_html(matches)  -> str   la sección «Récords de la temporada» (vacía si no hay partidos)
  CSS                             estilos (clases «fm-» y «rcd-»)
"""
from __future__ import annotations

import html

import pandas as pd

from . import config, db, nombres

e = html.escape
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")


def _coma(v, d: int = 1) -> str:
    return f"{float(v):.{d}f}".replace(".", ",")


def _mil(n) -> str:
    return f"{int(round(float(n))):,}".replace(",", ".")


def _fecha(d) -> str:
    d = pd.Timestamp(d)
    return f"{d.day} de {MESES[d.month - 1]}"


def _pl(n: int, uno: str, varios: str) -> str:
    return f"{n} {uno if n == 1 else varios}"


# ----------------------------------------------------------------------------- En forma
def _clase(n: float) -> str:
    return "n9" if n >= 9 else "n8" if n >= 8 else "n7" if n >= 7 else "n6" if n >= 6 else "n5"


def _nota(n: float) -> str:
    return "10" if n >= 9.95 else _coma(n, 1)


def calcular_forma(matches: pd.DataFrame, cuantos: int = 10) -> list:
    """Los que mejor nota llevan en sus cinco últimos partidos con 30 minutos o más. Cada uno: pid, player, team, media, ult, notas
    (las cinco, de la más antigua a la más reciente, con el partido de cada una)."""
    from . import report as R
    from .temporada_extra import _pid, _temporada
    season, p, eqs = _temporada(matches)
    if p.empty:
        return []
    filas = []
    for r in p.itertuples():
        for nombre, v in R._notas_full(r.match_id).items():
            mins = v["cl"][4]
            if mins < 30:
                continue
            pid = v.get("pid")
            pid = _pid(pid) if pid == pid and pid is not None else nombre
            filas.append((pid, nombre, v["team"], r.match_id, r.date, int(r.matchday) if r.matchday == r.matchday else 0,
                          v["nota"], v["cifras"], r.home, r.away, int(r.fthg), int(r.ftag)))
    if not filas:
        return []
    D = pd.DataFrame(filas, columns=["pid", "player", "team", "mid", "date", "j", "nota", "cifras", "home", "away", "gh", "ga"])
    al = nombres.alias()      # después de sacar las notas (van por nombre): un solo nombre por jugador
    D["player"] = [al.get((t, n), n) for t, n in zip(D.team, D.player)]
    ult2 = {}
    for t in eqs:
        ult2[t] = set(p[(p.home == t) | (p.away == t)].match_id.tail(2))
    out = []
    for (pid, tm), g in D.sort_values(["date", "mid"]).groupby(["pid", "team"]):
        if len(g) < 5:
            continue
        l5 = g.tail(5)
        if l5.mid.iloc[-1] not in ult2.get(tm, set()):
            continue
        out.append({"pid": pid, "player": l5.player.iloc[-1], "team": tm, "media": float(l5.nota.mean()), "ult": float(l5.nota.iloc[-1]),
                    "notas": [(float(q.nota), q.j, q.home, q.away, q.gh, q.ga, q.cifras) for q in l5.itertuples()]})
    out.sort(key=lambda o: (-o["media"], -o["ult"], o["player"]))
    return out[:cuantos]


def _chips(notas) -> str:
    sp = []
    for n, j, h, a, gh, ga, cif in notas:
        tt = f"J{j} · {nombres.corto(h)} {gh}-{ga} {nombres.corto(a)}" + (" · " + ", ".join(cif) if cif else "")
        sp.append(f"<span class='fm-n {_clase(n)}' title='{e(tt)}'>{_nota(n)}</span>")
    return f"<span class='fm-t' aria-label='Sus cinco últimas notas'>{''.join(sp)}</span>"


def forma_html(matches: pd.DataFrame) -> str:
    from . import crests
    from .temporada_extra import _cr, _eq, _jug, _seguro

    @_seguro()
    def _go():
        F = calcular_forma(matches)
        if len(F) < 5:
            return ""
        o = F[0]
        lider = (f"<a class='ld-top' href='#j/{e(o['pid'])}' aria-label='{e(o['player'])}, nota media {_coma(o['media'], 2)}'><span class='ld-cr'>{crests.img(o['team'], 50)}</span>"
                 f"<span class='ld-nm'><b>{e(o['player'])}</b><small>{e(nombres.corto(o['team']))}</small></span>"
                 f"<span class='ld-v'>{_coma(o['media'], 2)}<small>nota media</small></span></a>"
                 f"<div class='fm-lt'>{_chips(o['notas'])}</div>")

        def fila(i, x):
            return (f"<div class='fm-r'><span class='fm-pos'>{i}.º</span>{_cr(x['team'], 22, True)}"
                    f"<span class='fm-nm'>{_jug(x['pid'], x['player'])}<small>{_eq(x['team'])}</small></span>{_chips(x['notas'])}"
                    f"<em>{_coma(x['media'], 2)}</em></div>")
        vistas = "".join(fila(i, x) for i, x in enumerate(F[1:5], 2))
        resto = F[5:10]
        mas = (f"<details class='pl-dd fm-dd'><summary>Del sexto al décimo</summary><div class='fm-list'>"
               f"{''.join(fila(i, x) for i, x in enumerate(resto, 6))}</div></details>") if resto else ""
        return (f"<section class='panel st-sec' id='est-forma'><h2>En forma</h2>"
                f"<p class='note'>Los jugadores con mejor nota media en sus cinco últimos partidos: quién está en racha ahora y no en toda la temporada.</p>"
                f"<div class='box ldr ld1 fm-box'><h4>Los cinco últimos partidos<span>nota media</span></h4>{lider}"
                f"<div class='fm-list'>{vistas}</div>{mas}"
                f"<p class='tx-nota'>La nota es la de cada partido en la web, de 4 a 10. Cuentan los partidos de 30 minutos o más, y solo entran los que han jugado alguno "
                f"de los dos últimos de su equipo. Pasa el ratón o toca una casilla para ver el partido.</p></div></section>")
    return _go()


# ----------------------------------------------------------------------------- Récords
def _minuto_letra(m: int) -> str:
    return "en el primer minuto" if m <= 1 else nombres.letra9(f"en el minuto {m}")


def records_html(matches: pd.DataFrame, temporada: bool = False) -> str:
    """`temporada`: va en la pestaña Temporada (21/12/2026), con el título de bloque de esa pestaña en lugar de la sección de Estadísticas."""
    from . import crests
    from .temporada_extra import _goles, _pid, _seguro, _sids, _slug, _temporada

    @_seguro()
    def _go():
        season, p, eqs = _temporada(matches)
        if len(p) < max(4, len(eqs) // 2):
            return ""
        sids = _sids()
        c = lambda t: nombres.corto(t)

        def href(mid, equipo):
            return "#" + (sids.get(mid) or _slug(equipo))

        def tarjeta(etq, cifra, unidad, equipos, titulo, texto, enlace):
            cr = "".join(crests.img(t, 30) for t in equipos)
            return (f"<a class='rcd-c' href='{e(enlace)}'><span class='rcd-k'>{etq}</span><span class='rcd-b'><span class='rcd-cr'>{cr}</span>"
                    f"<b>{cifra}</b><span class='rcd-u'>{unidad}</span></span><strong>{titulo}</strong><span class='rcd-t'>{texto}</span></a>")
        T = []     # en el orden en que salen
        q = p.assign(dif=(p.fthg - p.ftag).abs(), tot=p.fthg + p.ftag)
        marc = lambda r: f"{int(r.fthg)}-{int(r.ftag)}"
        par = lambda r: f"{e(c(r.home))} {marc(r)} {e(c(r.away))}"
        pie = lambda r: f"Jornada {int(r.matchday)}, {_fecha(r.date)}." if r.matchday == r.matchday else f"{_fecha(r.date)}."
        # 1 · mayor goleada
        g = q.sort_values(["dif", "tot", "date"], ascending=False).iloc[0]
        gana = g.home if g.fthg > g.ftag else g.away
        T.append(("goleada", tarjeta("Mayor goleada", int(g.dif), "goles de diferencia", [g.home, g.away], par(g),
                                     f"{pie(g)} Ganó {e(nombres.el(gana))}.", href(g.match_id, gana))))
        # 2 · más goles
        g = q.sort_values(["tot", "dif", "date"], ascending=[False, True, False]).iloc[0]
        T.append(("goles", tarjeta("Más goles en un partido", int(g.tot), "goles", [g.home, g.away], par(g), pie(g), href(g.match_id, g.home))))
        # 3 · gol más rápido (con el minuto de la narración)
        try:
            gs = db.query("SELECT match_id, jugador, team, minuto FROM pbp_shots WHERE season=? AND resultado='gol' AND jugador IS NOT NULL ORDER BY minuto, match_id LIMIT 1", (season,))
            if len(gs) and gs.minuto.iloc[0] == gs.minuto.iloc[0]:
                x = gs.iloc[0]
                r = p[p.match_id == x.match_id]
                if len(r):
                    r = r.iloc[0]
                    m = int(float(x.minuto)) + 1
                    T.append(("rapido", tarjeta("Gol más rápido", f"{m}'", "minuto", [x.team], e(str(x.jugador)),
                                                f"Marcó {_minuto_letra(m)}, en el {par(r)}. {pie(r)}", href(x.match_id, x.team))))
        except Exception as ex:
            print(f"[aviso] récord del gol más rápido: {ex}")
        # 4 · mayor remontada (con la narración, solo en los partidos donde cuadra con el marcador)
        G = _goles(p)
        mejor = None
        for r in p.itertuples():
            if r.match_id not in G or r.fthg == r.ftag:
                continue
            gana_local = r.fthg > r.ftag
            h = a = 0
            peor = (0, 0, 0)       # desventaja máxima del que acabó ganando, y el marcador en ese momento
            for s in G[r.match_id]["lados"]:
                h += s == "home"; a += s == "away"
                d = (a - h) if gana_local else (h - a)
                if d > peor[0]:
                    peor = (d, h, a)
            if peor[0] >= 1:
                k = (peor[0], int(r.fthg + r.ftag), pd.Timestamp(r.date).value)
                if mejor is None or k > mejor[0]:
                    mejor = (k, r, peor)
        if mejor:
            _, r, (d, h, a) = mejor
            gana = r.home if r.fthg > r.ftag else r.away
            rival = r.away if gana == r.home else r.home
            frase = f"{nombres.el(gana, True)} ganó {nombres.al(rival)} tras ir perdiendo {h}-{a}."
            T.append(("remontada", tarjeta("Mayor remontada", d, "gol de desventaja" if d == 1 else "goles de desventaja", [r.home, r.away], par(r),
                                           f"{e(frase)} {pie(r)}", href(r.match_id, gana))))
        # 5 · más tarjetas
        t = p.assign(am=p.hy.fillna(0) + p.ay.fillna(0), ro=p.hr.fillna(0) + p.ar.fillna(0))
        t = t.assign(tar=t.am + t.ro)
        if t.tar.max() > 0 and p.hy.notna().any():
            g = t.sort_values(["tar", "ro", "date"], ascending=False).iloc[0]
            det = f"{_pl(int(g.am), 'amarilla', 'amarillas')}" + (f" y {_pl(int(g.ro), 'roja', 'rojas')}" if g.ro else "")
            T.append(("tarjetas", tarjeta("Más tarjetas en un partido", int(g.tar), "tarjetas", [g.home, g.away], par(g),
                                          f"{pie(g)} {(lambda x: x[0].upper() + x[1:])(nombres.letra9(det))}.", href(g.match_id, g.home))))
        # 6 · mayor posesión
        if p.hposs.notna().any():
            pp = p[p.hposs.notna()].assign(pm=lambda d: d.hposs.where(d.hposs >= 50, 100 - d.hposs))
            g = pp.sort_values(["pm", "date"], ascending=False).iloc[0]
            eq = g.home if g.hposs >= 50 else g.away
            T.append(("posesion", tarjeta("Más posesión en un partido", _coma(g.pm, 1), "% del balón", [eq], f"{e(c(eq))}",
                                          f"{par(g)}. {pie(g)}", href(g.match_id, eq))))
        # 7 · más tiros de un equipo
        if p.hs.notna().any() and p.as_.notna().any():
            tt = p[p.hs.notna() & p.as_.notna()].assign(tm=lambda d: d[["hs", "as_"]].max(axis=1))
            g = tt.sort_values(["tm", "date"], ascending=False).iloc[0]
            eq, rv = (g.home, g.away) if g.hs >= g.as_ else (g.away, g.home)
            T.append(("tiros", tarjeta("Más tiros de un equipo", int(g.tm), "tiros", [eq], f"{e(c(eq))}",
                                       f"{e(nombres.letra9(f'{int(g.tm)} tiros frente a {int(min(g.hs, g.as_))} del {c(rv)}.'))} {pie(g)}", href(g.match_id, eq))))
        # 8 y 9 · las rachas, por fechas (los adelantados y aplazados descuadran la cuenta de jornadas)
        res = {}
        for r in p.itertuples():
            for tm, gf, ga in ((r.home, r.fthg, r.ftag), (r.away, r.ftag, r.fthg)):
                res.setdefault(tm, []).append((("G" if gf > ga else "E" if gf == ga else "P"), r.date))

        def racha(ok):
            mejor = None
            for tm, L in res.items():
                cur = 0
                for i, (x, _) in enumerate(L):
                    cur = cur + 1 if x in ok else 0
                    k = (cur, i == len(L) - 1, tm)
                    if cur and (mejor is None or (k[0], k[1]) > (mejor[0][0], mejor[0][1]) or (k[:2] == mejor[0][:2] and tm < mejor[0][2])):
                        mejor = (k, tm, L[i - cur + 1][1], L[i][1], i == len(L) - 1, i - cur + 1 == 0)
            return mejor
        for clave, etq, ok, sub in (("victorias", "Más victorias seguidas", {"G"}, "victorias"), ("invicta", "Más partidos sin perder", {"G", "E"}, "partidos")):
            m = racha(ok)
            if not m or m[0][0] < 3:
                continue
            (n, _, _), tm, d1, d2, sigue, desde0 = m
            cuando = ("Desde el primer partido, y sigue" if desde0 and sigue else f"Desde el {_fecha(d1)}, y sigue" if sigue
                      else f"Del {_fecha(d1)} al {_fecha(d2)}")
            T.append((clave, tarjeta(etq, n, "seguidas" if sub == "victorias" else "seguidos", [tm], e(c(tm)), cuando + ".", "#" + _slug(tm))))
        # 10 · lo que tenía «Récords de la temporada» de Temporada (quitado el 20/12/2026 por repetido): sin ganar, casa, fuera y porterías a cero
        m = racha({"E", "P"})
        if m and m[0][0] >= 3:
            (n, _, _), tm, d1, d2, sigue, desde0 = m
            cuando = ("Desde el primer partido, y sigue" if desde0 and sigue else f"Desde el {_fecha(d1)}, y sigue" if sigue
                      else f"Del {_fecha(d1)} al {_fecha(d2)}")
            T.append(("singanar", tarjeta("Más partidos sin ganar", n, "seguidos", [tm], e(c(tm)), cuando + ".", "#" + _slug(tm))))
        pts3 = lambda a_, b_: 3 if a_ > b_ else 1 if a_ == b_ else 0
        casa, fuera, cero = {}, {}, {}
        for r in p.itertuples():
            casa.setdefault(r.home, [0, 0]); fuera.setdefault(r.away, [0, 0])
            casa[r.home][0] += pts3(r.fthg, r.ftag); casa[r.home][1] += 1
            fuera[r.away][0] += pts3(r.ftag, r.fthg); fuera[r.away][1] += 1
            cero[r.home] = cero.get(r.home, 0) + (r.ftag == 0); cero[r.away] = cero.get(r.away, 0) + (r.fthg == 0)
        if casa and fuera:
            bc = min(casa, key=lambda t_: (-casa[t_][0] / casa[t_][1], -casa[t_][0], t_))
            bf = min(fuera, key=lambda t_: (-fuera[t_][0] / fuera[t_][1], -fuera[t_][0], t_))
            T.append(("casa", tarjeta("Mejor en casa", casa[bc][0], "puntos", [bc], e(c(bc)), f"Puntos de {3 * casa[bc][1]} en casa.", "#" + _slug(bc))))
            T.append(("fuera", tarjeta("Mejor fuera", fuera[bf][0], "puntos", [bf], e(c(bf)), f"Puntos de {3 * fuera[bf][1]} fuera.", "#" + _slug(bf))))
        if cero and max(cero.values()) > 0:
            bz = min(cero, key=lambda t_: (-cero[t_], t_))
            T.append(("cero", tarjeta("Más porterías a cero", cero[bz], "partidos", [bz], e(c(bz)), f"En {len(res[bz])} partidos.", "#" + _slug(bz))))
        if not T:
            return ""
        orden = ["goleada", "goles", "rapido", "remontada"]
        vis = [h for k, h in T if k in orden]
        resto = [h for k, h in T if k not in orden]
        if len(vis) < 4:                       # si falta alguno de los cuatro (sin narración), se completa con los siguientes
            falta = 4 - len(vis)
            vis += resto[:falta]
            resto = resto[falta:]
        mas = (f"<details class='pl-dd rcd-dd'><summary>Ver todos los récords</summary><div class='rcd-g'>{''.join(resto)}</div></details>" if resto else "")
        cuerpo = (f"<p class='note'>Lo más grande que ha pasado en lo que va de liga. Cada tarjeta lleva al partido.</p>"
                  f"<div class='rcd-g'>{''.join(vis)}</div>{mas}")
        if temporada:
            return f"<section id='t-records'><div class='sub-h'><h2>Récords de la temporada</h2></div>{cuerpo}</section>"
        return f"<section class='panel st-sec' id='est-records'><h2>Récords de la temporada</h2>{cuerpo}</section>"
    return _go()


CSS = """
/* En forma (20/12/2026) */
.fm-lt { padding: 12px 14px 4px; }
.fm-t { display: inline-grid; grid-template-columns: repeat(5, 38px); gap: 4px; }
.fm-lt .fm-t { grid-template-columns: repeat(5, minmax(0, 1fr)); display: grid; max-width: 260px; }
.fm-n { display: block; padding: 6px 0; text-align: center; font: 700 13px/1 var(--display); font-variant-numeric: tabular-nums; cursor: default; }
.fm-n.n9 { background: #14532d; color: #fff; } .fm-n.n8 { background: #1e7a3c; color: #fff; } .fm-n.n7 { background: #cfe5d6; color: #14361f; }
.fm-n.n6 { background: #e9eef3; color: #12263a; } .fm-n.n5 { background: #f1cfca; color: #6b1d16; }
.fm-list { display: grid; grid-template-columns: minmax(0, 1fr); }
.fm-r { display: grid; grid-template-columns: 34px 22px minmax(0, 1fr) auto 58px; gap: 4px 10px; align-items: center; padding: 8px 14px; border-top: 1px solid #edf0f3; }
.fm-pos { justify-self: start; background: #f0b23e; color: #12263a; font: 700 11.5px/1 var(--display); letter-spacing: .04em; padding: 5px 0; min-width: 30px; text-align: center; }
.fm-nm { min-width: 0; display: grid; gap: 1px; }
.fm-nm a.pl { font: 700 14px/1.2 var(--display); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.fm-nm small { font: 500 12px var(--display); color: var(--muted); }
.fm-r em { font: 400 22px/1 var(--titular, "Anton", sans-serif); font-style: normal; text-align: right; color: #12263a; font-variant-numeric: tabular-nums; }
.fm-box .fm-dd { margin: 0 14px 12px; } .fm-box .fm-dd .fm-list { margin: 0 -14px; }
.fm-box .tx-nota { margin: 0; padding: 8px 14px 10px; font-size: 12.5px; color: var(--muted); text-align: justify; border-top: 1px solid #edf0f3; }
@media (max-width: 640px) {
  .fm-r { grid-template-columns: 34px 22px minmax(0, 1fr) 54px; padding: 8px 12px; }
  .fm-r .fm-t { grid-column: 3 / -1; grid-row: 2; grid-template-columns: repeat(5, minmax(0, 1fr)); display: grid; }
}
/* Récords de la temporada (20/12/2026) */
.rcd-g { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 235px), 1fr)); gap: 10px; }
a.rcd-c { display: grid; gap: 6px; align-content: start; padding: 14px 14px 14px 18px; background: #fff; color: inherit; text-decoration: none; position: relative;
  box-shadow: var(--sh, 0 1px 3px rgba(18,38,58,.12)); transition: transform .18s, box-shadow .18s; }
a.rcd-c::before { content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 4px; background: #f0b23e; }
a.rcd-c:hover { transform: translateY(-2px); box-shadow: 0 10px 22px -14px rgba(18,38,58,.6); }
.rcd-k { font: 700 11px var(--display); text-transform: uppercase; letter-spacing: .08em; color: var(--muted); }
.rcd-b { display: flex; align-items: center; gap: 10px; }
.rcd-cr { display: inline-flex; gap: 2px; } .rcd-b b { font: 400 34px/1 var(--titular, "Anton", sans-serif); color: #12263a; font-variant-numeric: tabular-nums; }
.rcd-u { font: 500 12px/1.2 var(--display); color: var(--muted); }
a.rcd-c strong { font: 700 14.5px/1.25 var(--display); color: #12263a; }
.rcd-t { font-size: 12.5px; line-height: 1.4; color: var(--muted); text-align: justify; }
.rcd-dd .rcd-g { margin-top: 0; }
"""
