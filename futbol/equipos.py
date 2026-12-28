"""Ficha de cada equipo: cómo va, cómo juega (frente a la liga), según el marcador, la plantilla, sus partidos,
en casa y fuera y lo que se cuenta de él. Una sección por equipo dentro del panel (se abre con #t-<equipo>)."""
from __future__ import annotations

import html
import re
import unicodedata
import urllib.parse

import numpy as np
import pandas as pd

from . import config, db
from . import nombres as N
from . import banderas as B

e = html.escape


from .crests import tslug  # noqa: E402,F401  (el id de la ficha lo pone también cada escudo)



def bajas_linea(team: str) -> str:
    """P22 (21/12/2026): arriba de «La plantilla», quién está fuera ahora (de `bajas.json`, con la misma caducidad que la ficha del
    partido: `bajas.active_for` y `sigue`), con el motivo y la vuelta prevista si la hay. El nombre es un enlace `a.pl`, así que lleva
    pegado el icono de baja o sanción de siempre (`report.estados_css`)."""
    from . import bajas as BJ
    from . import report as R
    try:
        L = BJ.active_for(team, pd.Timestamp.now().normalize())
    except Exception:
        L = []
    try:    # y los sancionados del próximo partido, por el mismo camino que la ficha del partido (`sanciones.status`)
        from . import sanciones
        m = R.MATCHES_REF.get("m")
        if id(m) not in R._APERC:
            R._APERC.clear()
            R._APERC[id(m)] = sanciones.status(m)
        L = list(L) + sanciones.as_bajas(team, R._APERC[id(m)])
    except Exception as ex:
        print(f"[aviso] sancionados de {team}: {ex}")
    vistos, it = set(), ""
    for b in L:
        if b["jugador"] in vistos:
            continue
        vistos.add(b["jugador"])
        mo, vu = R.baja_motivo(b), R.baja_vuelta(b)
        if vu:
            mo = R._re_plazo.sub("", mo).strip() or mo
        vt = ""
        if vu:
            k, _, v = vu.partition(": ")
            vt = f"<em class='bjv'><small>{e(k) if v else 'Vuelta'}</small>{e(v or vu)}</em>"
        it += f"<li><b>{R.jl(b['jugador'], team)}</b><span>{e(mo)}</span>{vt}</li>"
    if not it:
        return "<p class='pl-bj pl-bj-0'><span class='pl-bj-t'>Bajas</span>Sin bajas confirmadas</p>"
    return f"<div class='pl-bj'><span class='pl-bj-t'>Bajas</span><ul>{it}</ul></div>"


def _tit_txt(pj: int, tit: int) -> str:
    """«15 partidos, todos de titular», «3 partidos, desde el banquillo», «14 partidos (11 de titular)» (12/12/2026)."""
    p = f"{pj} {'partido' if pj == 1 else 'partidos'}"
    if pj and tit == pj:
        return p + (", de titular" if pj == 1 else ", todos de titular")
    if tit == 0:
        return p + (", saliendo del banquillo" if pj == 1 else ", todos desde el banquillo")
    return f"{p} ({tit} de titular)"

def _f(v, d=1):
    return f"{v:.{d}f}".replace(".", ",") if v == v and v is not None else "–"


# métricas de la ficha (columna, nombre, momento, más es mejor)
PERFIL = [("posesion", "Posesión", "ataque", None), ("tiros", "Tiros por partido", "ataque", True),
          ("xg", "xG a favor", "ataque", True), ("xg_tiro", "Calidad de cada tiro (xG)", "ataque", True),
          ("pct_area", "Tiros desde dentro del área", "ataque", None), ("pct_centro", "Ocasiones tras centro", "ataque", None),
          ("pct_largo", "Juego directo (balón largo)", "ataque", None),
          ("tiros_c", "Tiros que concede", "defensa", False), ("xg_c", "xG que concede", "defensa", False),
          ("pct_faltas_alto", "Faltas en campo rival (presión)", "defensa", None),
          ("fueras_juego_provocados", "Fueras de juego que provoca", "defensa", None),
          ("cabeza_c", "Remates de cabeza que concede", "defensa", False),
          ("tiros_contra", "Tiros al contragolpe", "transicion", True), ("tiros_contra_c", "Contragolpes que sufre", "transicion", False),
          ("corners", "Córners a favor", "abp", True), ("xg_abp", "xG a balón parado", "abp", True),
          ("tiros_abp_c", "Tiros a balón parado que concede", "abp", False)]
# Orden de la ficha de equipo (P21, aprobado el 21/12/2026). «En casa y fuera» va dentro de «A favor y en contra» y «Según el marcador», dentro de «Cómo juega».
ORDEN_EQUIPO = ("30", "partidos", "plantilla", "fichajes", "queda", "afavor", "juega", "donde", "Mapa de tiros", "Cuándo marca y cuándo encaja", "contra",
                "alturas", "momentos", "penaltis", "De dónde son", "ent", "hist", "prensa")
# P16 (21/12/2026): lo que «A favor y en contra» ya compara con la liga no se repite en «Cómo juega»
PERFIL_EN_AFAVOR = {"posesion", "tiros", "tiros_c", "xg", "xg_c", "fueras_juego_provocados", "corners"}   # y las de «El equipo en 30 segundos»
MOMENTO = {"ataque": "Con balón", "defensa": "Sin balón", "transicion": "Transiciones", "abp": "Balón parado"}


def _fmt(col, v):
    if v is None or v != v:
        return "–"
    if col.startswith("pct_"):
        return f"{100 * v:.0f} %"
    if col == "posesion":
        return f"{v:.0f} %"
    return _f(v, 2) if col.startswith("xg") else _f(v, 1)


def _rank(tab: pd.DataFrame, col: str, team: str, mas: bool | None) -> tuple[int, int] | None:
    s = tab[col].dropna() if col in tab else pd.Series(dtype=float)
    if team not in s.index or len(s) < 5:
        return None
    asc = mas is False   # «menos es mejor»: el 1.º es el que menos
    r = s.rank(ascending=asc, method="min")
    return int(r[team]) if mas is not None else int(s.rank(ascending=False, method="min")[team]), len(s)


def _resumen(team: str, st: dict, P: dict, tab: pd.DataFrame, form5: int | None, con_puesto: bool = True) -> list[str]:
    """El equipo en cuatro o cinco frases. `con_puesto`: la primera, con el puesto y los puntos (21/12/2026: la ficha la quita porque
    la tarjeta de Liga, dentro del mismo bloque, ya lo dice)."""
    out = []
    if st and con_puesto:
        cuenta = lambda k, uno, varios: (f"ningún {uno}" if k == 0 else f"1 {uno}" if k == 1 else f"{k} {varios}")
        out.append(f"{N.el(team, True)} es {st['pos']}.{'ª' if team in N.FEMENINO or N.oficial(team) in N.FEMENINO else 'º'} con {st['pts']} puntos en {st['pj']} partidos "
                   f"({cuenta(st['g'], 'victoria', 'victorias').replace('ningún victoria', 'ninguna victoria')}, "
                   f"{cuenta(st['e'], 'empate', 'empates')} y {cuenta(st['p'], 'derrota', 'derrotas').replace('ningún derrota', 'ninguna derrota')}).")
    if form5 is not None:
        out.append(f"En los cinco últimos ha sumado {form5} de 15 puntos.")
    if P:
        # las cifras del texto, de la temporada (como el puesto y la fila de cifras de debajo: 11/12/2026)
        val = lambda c: tab.at[team, c] if (c in tab.columns and team in tab.index) else P.get(c)
        bits = []
        pos = val("posesion")
        if pos == pos and pos is not None:
            bits.append(f"juega con el balón ({pos:.0f} % de posesión)" if pos >= 55 else
                        f"juega con poco balón ({pos:.0f} %)" if pos <= 45 else f"reparte el balón ({pos:.0f} % de posesión)")
        rk = _rank(tab, "pct_faltas_alto", team, None)
        if rk and rk[0] <= max(3, rk[1] // 5):
            bits.append("presiona arriba")
        rk = _rank(tab, "pct_largo", team, None)
        if rk and rk[0] <= max(3, rk[1] // 5):
            bits.append("busca mucho el balón largo")
        if bits:
            out.append(f"{N.el(team, True)} " + (", ".join(bits[:-1]) + " y " + bits[-1] if len(bits) > 1 else bits[0]) + ".")
        # lo mejor y lo peor frente a la liga
        buenas = {"tiros": "Tira {v} veces por partido, de los que más.",
                  "xg_c": "Concede {v} xG por partido, de los registros más bajos de la liga.",
                  "corners": "Saca muchos córners ({v} por partido).", "xg_abp": "Hace daño a balón parado ({v} de xG por partido esta temporada).",
                  "tiros_contra": "Sale bien a la contra: {v} tiros por partido así esta temporada.", "xg": "Genera mucho peligro, {v} xG por partido.",
                  "tiros_c": "Le tiran {v} veces por partido, de los que menos."}
        malas = {"tiros": "Le cuesta llegar: {v} tiros por partido.", "xg_c": "Atrás concede mucho: {v} de xG en contra por partido.",
                 "tiros_abp_c": "Sufre a balón parado ({v} tiros en contra por partido esta temporada).",
                 "cabeza_c": "Sufre por arriba ({v} remates de cabeza en contra por partido esta temporada).",
                 "tiros_contra_c": "Le hacen daño a la contra ({v} tiros en contra por partido esta temporada).", "xg": "Genera poco peligro: {v} de xG por partido.",
                 "tiros_c": "Concede muchos tiros: {v} por partido."}
        mas_ = {c: m for c, _, _, m in PERFIL}

        def mejor(dic, bueno):
            best = None
            for col, txt in dic.items():
                rk = _rank(tab, col, team, mas_.get(col, True))
                if not rk:
                    continue
                pos_, n = rk
                q = pos_ if bueno else n - pos_ + 1     # 1 = lo mejor (bueno) / lo peor (malo)
                if q <= max(3, n // 5) and (best is None or q < best[0]):
                    best = (q, col, N.sin_cero(txt.format(v=_fmt(col, val(col)))))
            return best
        b = mejor(buenas, True)
        b2 = mejor({k: v for k, v in buenas.items() if not b or k != b[1]}, True) if b else None
        m_ = mejor(malas, False)
        atras = None     # dónde va la frase de lo que concede atrás, para que la de los goles encajados la siga sin contradecirla
        for x in (b, b2):
            if x and x[0] <= 2 or (x is b and x):
                out.append(x[2])
                if x[1] in ("xg_c", "tiros_c"):
                    atras = (len(out), "poco")
        if m_ and (not b or m_[1] != b[1]):
            out.append(m_[2])
            if m_[1] in ("xg_c", "tiros_c"):
                atras = (len(out), "mucho")
        d = P.get("goles_vs_xg")
        if d is not None and d == d and abs(d) >= 3:
            out.append(f"Está marcando {'más' if d > 0 else 'menos'} de lo que genera ({'+' if d > 0 else '−'}{abs(d):.0f} goles "
                       f"sobre su xG en lo que va de temporada), y eso suele {'corregirse' if d > 0 else 'acabar llegando'}.")
        d = P.get("goles_c_vs_xg")
        if d is not None and d == d and abs(d) >= 3:
            # «Atrás concede poco» y luego «encaja más»: no se contradicen, pero hay que decirlo así («aun así»)
            giro = atras and atras[1] == ("poco" if d > 0 else "mucho")
            frase = (f"{'Aun así, encaja' if giro else 'Encaja'} {'más' if d > 0 else 'menos'} de lo que dicen "
                     f"{'esas ocasiones' if giro else 'las ocasiones que concede'}: {abs(d):.0f} goles "
                     f"{'por encima' if d > 0 else 'por debajo'} de su xG en contra en lo que va de temporada.")
            if atras:
                out.insert(atras[0], frase)
            else:
                out.append(frase)
    return [N.letra9(x) for x in out]   # del uno al nueve en letra (20/12/2026)


def _bar1(col, p, mas):
    if p != p or p is None:
        return "<span class='tb'></span>"
    if mas is None:
        cls = "mid"
    else:
        good = p >= 0.7 if mas else p <= 0.3
        bad = p <= 0.3 if mas else p >= 0.7
        cls = "good" if good else ("bad" if bad else "mid")
    return f"<span class='tb'><i class='{cls}' style='width:{max(4, 100 * p):.0f}%'></i></span>"


def comp_html(team: str, m: pd.DataFrame, st: dict) -> str:
    """Tarjetas de Liga, Copa y Europa: en qué puesto va, si sigue vivo y sus partidos."""
    from . import crests
    from . import report as R
    cards = []
    if st and st.get("pos"):
        n_eq = len(set(m.home) | set(m.away)) if len(m) else 0
        n_eq = max(n_eq, 20 if not config.SEGUNDA else 22)
        z0, z1, z2 = config.ZONAS_TABLA   # las mismas zonas que la clasificación
        pos = int(st["pos"])
        zona = (f"En puestos de {config.ZONE_NAMES[0]}" if pos <= z0 else f"En puestos de {config.ZONE_NAMES[1]}" if pos <= z0 + z1
                else "En puestos de Conference" if pos <= z0 + z1 + config.ZONA_CONF
                else "En puestos de descenso" if pos > n_eq - z2 else "")
        if config.SEGUNDA and config.es_filial(team) and zona and "descenso" not in zona:
            zona = ""   # los filiales no pueden subir
        pl_ = lambda n, a, b: f"{n} {a if n == 1 else b}"
        rec = (f"<ul class='cp-l cp-rec'><li><span>{pl_(st.get('g', 0), 'victoria', 'victorias')}</span></li><li><span>{pl_(st.get('e', 0), 'empate', 'empates')}</span></li>"
               f"<li><span>{pl_(st.get('p', 0), 'derrota', 'derrotas')}</span></li></ul>")
        cards.append(("Liga", f"{pos}.º de {n_eq}", f"{st.get('pts', 0)} puntos en {st.get('pj', 0)} partidos" + (f" · {zona}" if zona else ""),
                      None, rec))
    try:
        from . import todas
        C = todas.competiciones(team)
    except Exception:
        C = []
    nombre = {"Copa": "Copa del Rey", "Champions": "Champions League"}
    if not any(c["comp"] == "Copa" for c in C) and not config.SEGUNDA:
        cards.append(("Copa del Rey", "Aún no ha debutado", "Los equipos de la Supercopa entran más tarde.", None, ""))
    for c in C:
        ps_ = ""
        for x in c["partidos"][-5:][::-1]:
            g = todas.ganador(pd.Series(x)) if c["comp"] not in ("Champions", "Europa League", "Conference") or "league" not in str(x.get("ronda", "")).lower() else None
            k = ("G" if x["gf"] > x["ga"] else "P" if x["gf"] < x["ga"] else ("G" if g == "yo" else "P" if g == "rival" else "E"))
            sc = (lambda a, b: f"{int(a)}-{int(b)}")   # 20/12/2026: el del equipo de la ficha primero, como en la frase de la tarjeta
            pen = f" ({sc(x['pf'], x['pa'])} pen.)" if x.get("pf") == x.get("pf") and x.get("pf") is not None and x["gf"] == x["ga"] else ""
            rd = todas.ronda_es(x.get("ronda", ""))
            ps_ += (f"<li class='cp-{k}'><span class='cp-v'>{R.ICO_CASA if x['home'] else R.ICO_AVION}</span>"
                    f"<span class='cp-r'>{crests.img(x['rival'], 16)}{e(x['rival'])}</span><b>{sc(x['gf'], x['ga'])}{pen}</b>"
                    f"<small>{e(rd.capitalize()) if rd and rd != 'fase liga' else pd.Timestamp(x['date']).strftime('%d/%m')}</small></li>")
        cards.append((nombre.get(c["comp"], c["comp"]), c["estado"], c["detalle"], c["ok"], f"<ul class='cp-l'>{ps_}</ul>" if ps_ else ""))
    if not cards:
        return ""
    html_ = "".join(f"<div class='cp{' cp-si' if ok is True else ' cp-no' if ok is False else ''}'><span class='cp-c'>{e(t)}</span>"
                    f"<b class='cp-e'>{e(es_)}</b><span class='cp-d'>{e(d)}</span>{ps_}</div>" for t, es_, d, ok, ps_ in cards)
    return f"<div class='cp-g'>{html_}</div>"


def team_page(team: str, matches: pd.DataFrame, T: pd.DataFrame, ref: pd.DataFrame, tab: pd.DataFrame, ps: pd.DataFrame,
              fichas: set, proximas: set, season: str) -> str:
    from . import crests
    from . import lectura as LE
    from . import report as R
    today = pd.Timestamp.today().normalize()
    m = matches[(matches.season == season) & ((matches.home == team) | (matches.away == team))].sort_values("date")
    pl = m[m.played]
    # clasificación
    S = R.season_stats(team, today + pd.Timedelta(days=1)) or {}
    g_ = e_ = p_ = 0
    seq, tits = [], []
    for r in pl.itertuples():
        casa = r.home == team
        gf, ga = (r.fthg, r.ftag) if casa else (r.ftag, r.fthg)
        k = "G" if gf > ga else ("E" if gf == ga else "P")
        seq.append(k)
        riv = r.away if casa else r.home
        from .tema import cid_de as _cd
        tits.append((N.corto(riv), int(gf), int(ga), casa, f"{pd.Timestamp(r.date):%d/%m}", R.slug(r.match_id), _cd(crests.img(riv, 20))))
        g_ += k == "G"; e_ += k == "E"; p_ += k == "P"
    st = {**S, "pj": len(pl), "g": g_, "e": e_, "p": p_} if S else {}
    form5 = sum(3 if k == "G" else 1 if k == "E" else 0 for k in seq[-5:]) if seq else None
    # racha: solo el color (la letra y el partido, en el title), el último junto al escudo y resaltado, como en Jornada
    from .tema import fm_i     # 18/12/2026: letra V/E/D y globo con los cinco partidos
    chips = "".join(fm_i(k, i == 0, i, *t) for i, (k, t) in enumerate(list(zip(seq, tits))[-5:][::-1]))
    P = LE.profile(T, team, today + pd.Timedelta(days=1)) or {}
    P = {k: (v if (k not in dict((c, 1) for c, *_ in PERFIL) or k in tab.columns) else np.nan) for k, v in P.items()}
    if not (P.get("xg") == P.get("xg") and (P.get("xg") or 0) > 0.3):   # sin xG no hay «marca más de lo que genera»
        P.pop("goles_vs_xg", None); P.pop("goles_c_vs_xg", None)
    if "goles_vs_xg" in P:
        # 19/12/2026: la misma base que las casillas de «El equipo en 30 segundos» (la temporada entera, con el xG de la tabla), no
        # los últimos 19 partidos del perfil: «+18 goles sobre su xG» no cuadraba con 3,26 de xG por partido
        sv = None
        if _XG_PARTIDO and {"hxg", "axg"} <= set(pl.columns):
            mm_ = pl[pl.hxg.notna() & pl.axg.notna()]
            if len(mm_) >= 5:
                casa_ = (mm_.home == team).to_numpy()
                xf, xc = np.where(casa_, mm_.hxg, mm_.axg), np.where(casa_, mm_.axg, mm_.hxg)
                gf_, gc_ = np.where(casa_, mm_.fthg, mm_.ftag), np.where(casa_, mm_.ftag, mm_.fthg)
                sv = (float(gf_.sum() - xf.sum()), float(gc_.sum() - xc.sum()), len(mm_))
        elif not _XG_PARTIDO:
            tt_ = T[(T.team == team) & (T.season == season)]
            ok_ = tt_.xg.notna() & tt_.xg_c.notna()
            if ok_.sum() >= 5:
                sv = (float(tt_.goles[ok_].sum() - tt_.xg[ok_].sum()), float(tt_.goles_c[ok_].sum() - tt_.xg_c[ok_].sum()), int(ok_.sum()))
        if sv:
            P["goles_vs_xg"], P["goles_c_vs_xg"], P["n_suerte"] = sv
        else:
            P.pop("goles_vs_xg", None); P.pop("goles_c_vs_xg", None)
    # cabecera
    nxt = m[~m.played & (m.date >= today)].head(1)
    nx_html = ""
    if len(nxt):
        r = nxt.iloc[0]
        riv = r.away if r.home == team else r.home
        hr = _href_sin_jugar(r.match_id, fichas, f"#a/{urllib.parse.quote(r.match_id)}")
        casa = r.home == team
        hora = ""
        if isinstance(r.time, str) and r.time[:2].isdigit():   # hora peninsular, como en la ficha del partido
            from .recap import kickoff_utc
            k_ = kickoff_utc(nxt).dt.tz_convert("Europe/Madrid").iloc[0]
            hora = f", {k_:%H:%M}" if k_ is not pd.NaT else ""
        nx_html = (f"<a class='tm-nx' href='{hr}'><span class='tm-nx-l'>Próximo partido</span>"
                   f"<span class='tm-nx-m'>{crests.img(riv, 34)}<b>{e(riv)}</b></span>"
                   f"<span class='tm-nx-d'>{R.ICO_CASA if casa else R.ICO_AVION} {'En casa' if casa else 'Fuera'} · {e(R._day_label(pd.Timestamp(r.date)))}{hora}</span>"
                   f"<span class='tm-nx-go'>Ver el partido <i class='fl'>→</i></span></a>")
    gf = int(sum((r.fthg if r.home == team else r.ftag) for r in pl.itertuples()))
    gc = int(sum((r.ftag if r.home == team else r.fthg) for r in pl.itertuples()))
    try:
        from . import entrenadores
        coach = nombre_entrenador((entrenadores.cargar().get(team) or {}).get("entrenador")) or None
    except Exception:
        coach = None
    estadio = R.stadium_name(team)
    meta = " · ".join(x for x in [f"Entrenador: <a class='en-a' href='#{ent_id(team)}'><b>{e(coach)}</b></a>" if coach else "", (f"<b>{e(estadio)}</b>" if estadio.lower().startswith("estadio") else f"Estadio: <b>{e(estadio)}</b>") if estadio else ""] if x)
    pl_ = lambda n, a, b: f"{n} {a if n == 1 else b}"
    from . import fotos as _fotos
    fn = _fotos.variante(team, 3)[0]   # la ficha de equipo enseña la tercera foto del estadio (o la segunda, o la principal)
    fbg = f";{_fotos.estilo(fn, 6.5, 2.0)}--ft:url(fotos/{fn})" if fn else ""
    head = (f"<header class='tm-h{' ft' if fn else ''}' style='--c:{crests.color(team)}{fbg}'>{crests.img(team, 72)}<div class='tm-hi'><h2>{N.doble(team)}</h2>"
            + (f"<p class='tm-meta nojust'>{meta}</p>" if meta else "")
            + "<p>" + N.sin_cero(f"{(str(st['pos']) + '.º · ' + str(st['pts']) + ' puntos · ') if st else ''}{pl_(st.get('g', 0), 'victoria', 'victorias')}, "
            f"{pl_(st.get('e', 0), 'empate', 'empates')}, {pl_(st.get('p', 0), 'derrota', 'derrotas')} · goles {gf}-{gc}") + "</p>"
            f"<span class='fm'>{chips}</span></div>{nx_html}</header>")
    out = [head]
    try:      # «Con el entrenador nuevo», «A estas alturas», «Lo que le queda», «Contra los de arriba y abajo» y «Momentos» (equipo_extra.py, 20/12/2026)
        from . import equipo_extra as _ee
        _eeb = _ee.bloques(team, matches, fichas)
    except Exception as ex:
        print(f"[aviso] bloques extra de {team}: {ex}")
        _eeb = {"ent": "", "tras": "", "hist": ""}
    # 21/12/2026 (P21): orden nuevo. Cada bloque se guarda en `B_` y al final se pone en su sitio (ver «orden de la ficha»)
    B_: dict = {}
    # › cómo va en cada competición: liga, copa y europa (va dentro de «El equipo en 30 segundos»)
    comp = comp_html(team, m, st)
    # › sus partidos (17/12/2026, pedido del usuario: justo antes de «El equipo en 30 segundos»): la tira de la temporada (opción A de los bocetos del 9/12/2026): una casilla por jornada con el
    # color del resultado, el escudo del rival y el marcador o la fecha; el próximo partido, marcado en ámbar
    m_ = m.assign(_j=m.matchday.fillna(99)).sort_values(["_j", "date"])
    cas, pts_, jug_, nx_ = "", 0, 0, False
    _pmd = pd.to_numeric(m_[~m_.played.astype(bool)].matchday, errors="coerce").min()   # primera jornada que le queda
    for r in m_.itertuples():
        home = r.home == team
        riv = r.away if home else r.home
        md = f"J{int(r.matchday)}" if r.matchday == r.matchday else ""
        donde = "en casa" if home else "fuera"
        if r.played:
            gf_, ga_ = (r.fthg, r.ftag) if home else (r.ftag, r.fthg)
            k = "G" if gf_ > ga_ else ("E" if gf_ == ga_ else "P")
            pts_ += {"G": 3, "E": 1, "P": 0}[k]; jug_ += 1
            hr = f"#{R.slug(r.match_id)}-final" if R.slug(r.match_id) + "-final" in fichas else f"#a/{urllib.parse.quote(r.match_id)}"
            pal = {"G": "Ganó", "E": "Empató", "P": "Perdió"}[k]
            cls, txt = f"tz r{k}", f"{int(gf_)}-{int(ga_)}"
            tit = f"{md} · {pal} {int(gf_)}-{int(ga_)} {'contra ' + N.el(riv) if home else 'en el campo ' + N.del_(riv)} ({pd.Timestamp(r.date):%d/%m})"
            if _pmd == _pmd and r.matchday == r.matchday and r.matchday > _pmd:   # jugado antes de su turno (14/12/2026)
                cls += " adl"; tit += " · partido adelantado"
        else:
            hr = _href_sin_jugar(r.match_id, fichas, f"#{tslug(riv)}")   # su previa o, si aún no la hay, el rival
            cls, txt = "tz pend" + ("" if nx_ else " nx"), f"{pd.Timestamp(r.date):%d/%m}"
            tit = f"{md} · {'Próximo partido: ' if not nx_ else ''}{riv}, {donde} ({pd.Timestamp(r.date):%d/%m})"
            nx_ = True
        cas += (f"<a class='{cls}' href='{hr}' title='{e(tit)}' aria-label='{e(tit)}'><small>{md}</small>{crests.img(riv, 26)}"
                f"<b>{txt}</b><em>{R.ICO_CASA if home else R.ICO_AVION}</em>{'<span class=tz-adl title=Adelantado><span class=tz-ll>Adelantado</span><span class=tz-lc>Adel.</span></span>' if ' adl' in cls else ''}</a>")
    if cas:
        quedan = len(m_) - jug_
        cab = (f"<div class='tz-sum'><span><b>{jug_}</b> {'jugado' if jug_ == 1 else 'jugados'}</span><span><b>{pts_}</b> puntos</span>"
               f"<span><b>{quedan}</b> por jugar</span><span class='tz-ley'><i class='rG'></i>Victoria <i class='rE'></i>Empate "
               f"<i class='rP'></i>Derrota <i class='pend'></i>Por jugar</span></div>")
        B_["partidos"] = R._cap("", "Sus partidos", f"{cab}<div class='tz-row' style='--n:{(len(m_) + 1) // 2}'>{cas}</div>"
                                "<p class='note'>Su marcador va primero. Pulsa una casilla para ver el partido.</p>")
    # › el equipo en 30 segundos
    fr = _resumen(team, st, P, tab, form5, con_puesto=not comp)   # el puesto y los puntos, una sola vez: en la tarjeta de Liga
    kp = ""
    for col, lab, mas in (("posesion", "Posesión", None), ("tiros", "Tiros por partido", True), ("xg", "xG a favor", True),
                          ("xg_c", "xG en contra", False), ("corners", "Córners a favor", True)):
        # la media de la temporada, como en Estadísticas y como el puesto de al lado (pedido por el usuario el 11/12/2026:
        # antes era la media ponderada del modelo y la Real salía con 6,2 córners aquí y 6,6 en Estadísticas)
        v = tab.at[team, col] if (col in tab.columns and team in tab.index) else P.get(col)
        if v is None or v != v:
            continue
        rk = _rank(tab, col, team, mas)
        p = LE.pct(ref, col, v) if col in ref.columns and not (_XG_PARTIDO and col in ("xg", "xg_c")) else np.nan
        if p != p and col in tab.columns:   # sin historia en la liga (el xG de Segunda): contra los de esta temporada
            p = LE.pct(tab, col, v)
        kp += (f"<div class='kp1'><span class='kp-l'>{e(lab)}</span><b>{_fmt(col, v)}</b>{_bar1(col, p, mas)}"
               f"<small>{f'{rk[0]}.º de {rk[1]}' if rk else ''}</small></div>")
    B_["30"] = R._cap("", "El equipo en 30 segundos", (f"<div class='ax-plan'>{R._vinetas(fr)}</div>" if fr else "")
                      + (f"<div class='kp-row'>{kp}</div><p class='note'>Media de la temporada y puesto en la liga.</p>" if kp else "")
                      + (f"<h4 class='an-h tm-sub'>Liga y Copa</h4>{comp}" if comp else ""), "ax-hero")
    try:      # «A favor y en contra» (C, aprobado el 19/12/2026): lo que hace y lo que concede, con su puesto
        from . import afavor as _af
        af_ = _af.tabla_equipo_html(team)
    except Exception as ex:
        af_ = ""
        print(f"[aviso] a favor y en contra de {team}: {ex}")
    try:      # «Por dónde ataca» (fichas_datos.py, 19/12/2026): solo Primera, donde hay posición de cada tiro
        from . import fichas_datos as _fd
        pd_ = _fd.equipo_html(team, config.DB_PATH, season)
        B_["donde"] = pd_ or ""
    except Exception as ex:
        print(f"[aviso] por dónde ataca {team}: {ex}")
    # › cómo juega, con «Según el marcador» dentro (P21) y sin las cifras que ya compara «A favor y en contra» (P16, 21/12/2026)
    if P:
        blocks = ""
        for mo, tit in MOMENTO.items():
            rows = ""
            for col, lab, mm, mas in PERFIL:
                if col in PERFIL_EN_AFAVOR or mm != mo or P.get(col) is None or P.get(col) != P.get(col):
                    continue
                # cifra, nivel y puesto, los tres de esta temporada (23/12/2026: con la media ponderada salía «alto · 11.º»,
                # y una cifra distinta de la de «El equipo en 30 segundos»)
                v = tab.at[team, col] if (col in tab.columns and team in tab.index) else np.nan
                de_temp = v == v
                v = v if de_temp else P[col]
                p = LE.pct(tab if de_temp else ref, col, v)
                rk = _rank(tab, col, team, mas) if de_temp else None
                rows += (f"<div class='tp-r'><span class='tp-n'>{e(lab)}</span>{_bar1(col, p, mas)}<b>{_fmt(col, v)}</b>"
                         f"<small>{LE.nivel(p)}{f' · {rk[0]}.º' if rk else ''}</small></div>")
            if rows:
                blocks += f"<div class='tp-m'><h4 class='an-h'>{e(tit)}</h4>{rows}</div>"
        juega_ = (f"<div class='tp-grid'>{blocks}</div><p class='note'>Media por partido de esta temporada. La barra lo compara con la liga, y al lado, su puesto.</p>") if blocks else ""
        est = ""
        for k, lab in (("gan", "Ganando"), ("emp", "Empatando"), ("per", "Perdiendo")):
            t90, c90 = P.get(f"t90_{k}"), P.get(f"tc90_{k}")
            if t90 == t90 and t90 is not None:
                est += (f"<div class='es-c'><h4>{lab}</h4><b class='es-p'>{_f(t90)}</b><p>" + N.sin_cero(f"tiros cada 90 minutos · le tiran {_f(c90)}"
                        f" · el equivalente a {(lambda q: N.letra9(f'{q} partido' + ('' if q == 1 else 's')))(round(P.get(f'min_{k}', 0) / 90))} así") + "</p></div>")
        if est:
            juega_ += f"<h4 class='an-h tm-sub'>Según el marcador</h4><div class='es-grid'>{est}</div>"
        if juega_:
            B_["juega"] = R._cap("@@N@@", "Cómo juega", juega_)
    from . import fichas_extra as FX   # cuándo marca y encaja, mapa de tiros y de dónde son (bocetos del 10/12/2026)
    _BTN = {"Cuándo marca y cuándo encaja": "Ver cuándo marca y cuándo encaja", "Mapa de tiros": "Ver el mapa de tiros"}
    res_fx = FX.equipo_resumenes(team, season, ps)      # C20 (20/12/2026): cada bloque plegado lleva a la vista una línea con lo principal
    for tit, body in FX.equipo_tras_juego(team, season):
        B_[tit] = R._cap("@@N@@", tit, R._pleg(_BTN.get(tit, "Ver " + tit.lower()), body, e(res_fx.get(tit, ""))))
    # 2 · la plantilla
    g = N.un_nombre(ps[(ps.team == team)]) if ps is not None and not ps.empty else pd.DataFrame()
    if not g.empty:
        pid = g.groupby("player").player_id.first().astype(str)
        a = g.groupby("player").agg(pj=("match_id", "nunique"), tit=("starter", "sum"), min=("minutes", "sum"),
                                    goles=("totalGoals", "sum"), asis=("goalAssists", "sum"), tiros=("totalShots", "sum"),
                                    am=("yellowCards", "sum"), ro=("redCards", "sum"))
        a["tarj"] = a.am + a.ro
        def lider(col, lab, unidad):
            x = a[a[col] > 0].sort_values([col, "min"], ascending=[False, True])
            if x.empty:
                return ""
            i, v = x.index[0], int(x[col].iloc[0])
            otros = ", ".join(f"<a href='#j/{pid.get(j, '')}'>{e(j)} {int(w)}</a>" for j, w in x[col].iloc[1:3].items())
            # 20/12/2026: «Después» fuera del enlace del líder y cada nombre con su propia ficha (la tarjeta entera sigue llevando al líder)
            return (f"<div class='ld'><span class='ld-n'><b>{v}</b><small>{e(unidad)}</small></span>"
                    f"<span class='ld-t'><small>{e(lab)}</small><a class='ld-a' href='#j/{pid.get(i, '')}'><b>{B.span(pid.get(i, ''))}{e(i)}</b></a>"
                    + (f"<span class='ld-o'>Después: {otros}</span>" if otros else "") + "</span></div>")
        lideres = (lider("goles", "Máximo goleador", "goles") + lider("asis", "Más asistencias", "asistencias")
                   + lider("tiros", "Más tiros", "tiros") + lider("tarj", "Más tarjetas", "tarjetas"))
        # la línea de cada uno sale de donde sale el puesto de su ficha (jugadores.lineas). Antes se tomaba la posición
        # más repetida de la temporada contando el banquillo («SUB» → centrocampista) y «RF»/«LF» no tenían grupo.
        from . import jugadores as _J
        lin = _J.lineas()
        a["grp"] = [lin.get(pid.get(i, ""), "") for i in a.index]
        ORD = {"POR": 0, "DEF": 1, "MED": 2, "DEL": 3}
        NOMG = {"POR": "Porteros", "DEF": "Defensas", "MED": "Centrocampistas", "DEL": "Delanteros"}
        from . import fichajes
        idos = fichajes.salida(team)
        grupos = ""
        for gname, x in sorted(a.groupby("grp"), key=lambda kv: ORD.get(kv[0], 9)):
            cards = ""
            for i, y in x.sort_values(["min", "tit"], ascending=False).iterrows():
                pid_ = pid.get(i, "")
                ido = idos.get(i)          # se ha ido en este mercado (22/12/2026): sus partidos siguen contando
                extra = " · ".join(t for t in [f"{int(y.goles)} {'gol' if int(y.goles) == 1 else 'goles'}" if y.goles else "",
                                               f"{int(y.asis)} asist." if y.asis else ""] if t)
                cards += (f"<a class='pj' href='#j/{pid_}'>{B.span(pid_)}<span class='pj-t'><b>{e(i)}</b>"
                          f"<small>{_tit_txt(int(y.pj), int(y.tit))}{(' · ' + extra) if extra else ''}"
                          + (f" · <em class='fc-fuera'>{'Rescindió su contrato' if ido['tipo'] == 'rescision' else 'Se fue ' + e(fichajes.al(ido['a']))}</em>" if ido else "") + "</small></span></a>")
            grupos += f"<h4 class='an-h pl-gh'>{e(NOMG.get(gname, 'Otros'))}</h4><div class='pj-grid'>{cards}</div>"
        B_["plantilla"] = R._cap("@@N@@", "La plantilla", f"{bajas_linea(team)}<div class='ld-grid'>{lideres}</div>{R._pleg('Ver toda la plantilla', grupos)}"
                                 f"<p class='note'>Por minutos jugados en Liga esta temporada.</p>")
    try:      # «Fichajes de invierno» (22/12/2026), pegado a la plantilla
        from . import fichajes_ui
        B_["fichajes"] = fichajes_ui.equipo_html(team, set(matches[matches.season == season].home))
    except Exception as ex:
        print(f"[aviso] fichajes de {team}: {ex}")
    for tit, body in FX.equipo_tras_plantilla(team, ps):
        B_[tit] = R._cap("@@N@@", tit, R._pleg("Ver de dónde son", body, e(res_fx.get(tit, ""))))
    try:      # los lanzadores de penaltis (W4, aprobado el 18/12/2026)
        from . import penaltis as _pn
        pn_ = _pn.equipo_html(team, season, R.jl)
        if pn_:
            B_["penaltis"] = R._cap("@@N@@", pn_[0], R._pleg("Ver los penaltis", pn_[1], _pn.resumen(team, season, R.jl)))
    except Exception as ex:
        print(f"[aviso] penaltis de {team}: {ex}")
    # › en casa y fuera: dentro de «A favor y en contra», plegado (P21)
    cf_html = ""
    def split(side):
        x = pl[(pl.home == team)] if side == "home" else pl[(pl.away == team)]
        if x.empty:
            return None
        gf_ = (x.fthg if side == "home" else x.ftag).astype(float)
        ga_ = (x.ftag if side == "home" else x.fthg).astype(float)
        pts = np.where(gf_ > ga_, 3, np.where(gf_ == ga_, 1, 0))
        t_ = T[(T.team == team) & (T.season == season) & (T.side == side)]
        return {"Puntos por partido": pts.mean(), "Goles a favor": gf_.mean(), "Goles en contra": ga_.mean(),
                "Tiros por partido": t_.tiros.mean() if len(t_) else np.nan, "xG a favor": t_.xg.mean() if len(t_) else np.nan,
                "n": len(x)}
    H, A = split("home"), split("away")
    if H and A:
        cmp_ = ""
        for k in ("Puntos por partido", "Goles a favor", "Goles en contra", "Tiros por partido", "xG a favor"):
            a_, b_ = H[k], A[k]
            if a_ != a_ or b_ != b_:
                continue
            low = k == "Goles en contra"
            sa, sb = ((1 / max(a_, .01)), (1 / max(b_, .01))) if low else (a_, b_)
            tot = (sa + sb) or 1
            fm = (lambda v: _f(v, 2)) if k.startswith("xG") or k.startswith("Puntos") else (lambda v: _f(v, 1))
            cmp_ += (f"<div class='cmp-r'><span class='va{' w' if sa > sb else ''}'>{fm(a_)}</span><span class='bars'><i class='ba' style='width:{100 * sa / tot:.0f}%'></i>"
                     f"<i class='bb' style='width:{100 * sb / tot:.0f}%'></i></span><span class='vb{' w' if sb > sa else ''}'>{fm(b_)}</span><small>{e(k)}</small></div>")
        cc = R._color_barra(team)   # opción B (11/12/2026): en casa con el color del club y fuera en gris
        res_cf = (f"En casa {_f(H['Puntos por partido'], 2)} puntos por partido; fuera, {_f(A['Puntos por partido'], 2)}."
                  if H["Puntos por partido"] == H["Puntos por partido"] and A["Puntos por partido"] == A["Puntos por partido"] else "")
        cf_html = ("<h4 class='an-h tm-sub'>En casa y fuera</h4>" + R._pleg("Ver en casa y fuera", f"<div class='cmp-grid' style='--ch:{cc};--ca:{R._GRIS_VIS}'><div class='cmp-hd'><span><i class='sw'></i><b>En casa · {H['n']} partidos</b></span>"
                          f"<span class='a'><b>Fuera · {A['n']} partidos</b><i class='sw a'></i></span></div>{cmp_}</div>", e(res_cf)))
    if af_ or cf_html:
        B_["afavor"] = R._cap("", "A favor y en contra", af_ + cf_html)
    pr = R.press_html(team, team, 6)
    if pr:
        B_["prensa"] = R._cap("@@N@@", "En la prensa", pr)
    # ---- orden de la ficha (P21, 21/12/2026) ----
    for k in ORDEN_EQUIPO:
        if k == "ent":
            out.append(_eeb["ent"])          # «Con el entrenador nuevo», pegado a «Sus entrenadores»
        elif k == "hist":
            out.append(_eeb.get("hist", ""))
        elif k in ("alturas", "queda", "contra", "momentos"):
            out.append(_eeb.get(k, ""))
        else:
            out.append(B_.get(k, ""))
    cuerpo, num = "", iter(range(1, 99))
    for x in out[1:]:
        cuerpo += re.sub(r"@@N@@", lambda _: str(next(num)), x)
    out = [head, cuerpo]
    return (f"<section class='detail team' id='{tslug(team)}' data-al='{e(N.al(team))}' hidden><a class='back' href='#v-equipos'>← Todos los equipos</a>"
            f"<div class='ax'>{''.join(out)}</div><a class='back' href='#v-equipos'>← Todos los equipos</a></section>")


def _href_sin_jugar(mid: str, fichas: set, otro: str) -> str:
    """Enlace a la ficha de un partido sin jugar: la previa (`p-…`) o la corta de lo que falta (`p-…-prox`); si no hay, `otro`."""
    from . import report as R
    sl = R.slug(mid)
    return f"#{sl}" if sl in fichas else (f"#{sl}-prox" if f"{sl}-prox" in fichas else otro)


def build(matches: pd.DataFrame, fichas: set, proximas: set | None = None) -> tuple[str, str]:
    """(vista con todos los equipos, fichas de equipo). `fichas`: ids de las secciones de partido que hay en el panel."""
    from . import crests
    from . import lectura as LE
    season = matches[matches.played].season.max()
    teams = sorted(set(matches[matches.season == season].home) | set(matches[matches.season == season].away))
    from . import entrenadores_historial as _eh
    _eh.PANEL_EQUIPOS = set(teams)
    T = LE.team_match_table()
    T["date"] = pd.to_datetime(T.date)
    today = pd.Timestamp.today().normalize() + pd.Timedelta(days=1)
    ref = LE.league_ref(T, today)
    cur = T[T.season == season]
    cols = [c for c, *_ in PERFIL if c in cur]
    tab = cur.groupby("team")[cols].mean()
    tab = tab[[c for c in tab.columns if (tab[c].fillna(0) != 0).sum() >= 5]]   # sin datos en la liga: fuera
    global _XG_PARTIDO
    _XG_PARTIDO = False
    if {"hxg", "axg"} <= set(matches.columns):
        # Segunda no tiene narración jugada a jugada desde 2024-25, pero los partidos de esta temporada traen los goles
        # esperados de cada equipo (aprobado por el usuario el 11/12/2026: «Claves en números» con xG donde haya datos).
        # 13/12/2026: en Primera también, para que la ficha diga lo mismo que Estadísticas y que la ficha del partido
        # (el Betis salía con 1,76 aquí y 1,51 en Estadísticas: la ficha usaba el xG de la narración)
        mm = matches[(matches.season == season) & matches.played & matches.hxg.notna() & matches.axg.notna()]
        if len(mm) >= 10:
            lado = pd.concat([pd.DataFrame({"team": mm.home, "xg": mm.hxg, "xg_c": mm.axg}),
                              pd.DataFrame({"team": mm.away, "xg": mm.axg, "xg_c": mm.hxg})])
            tab = tab.drop(columns=[c for c in ("xg", "xg_c") if c in tab.columns])
            tab = tab.join(lado.groupby("team")[["xg", "xg_c"]].mean().astype(float), how="outer")
            _XG_PARTIDO = True
    try:
        ids = set(matches[matches.season == season].match_id)
        ps = db.query("SELECT * FROM player_stats")
        ps = ps[ps.match_id.isin(ids)]
    except Exception:
        ps = pd.DataFrame()
    try:
        from . import afavor as _af
        _af.preparar(matches)
        from . import fichas_datos as _fd
        pages = [_af.recursos(), _fd.recursos()]    # estilos y selectores de «A favor y en contra» (A, B y C) y de los bloques de fichas_datos, una sola vez
    except Exception as ex:
        print(f"[aviso] a favor y en contra: {ex}")
        try:
            from . import fichas_datos as _fd
            pages = [_fd.recursos()]
        except Exception:
            pages = []
    try:
        from . import entrenadores_historial as _eh0
        _eh0.reiniciar()
    except Exception as ex:
        print(f"[aviso] historial de entrenadores: {ex}")
    for t in teams:
        try:
            pages.append(team_page(t, matches, T, ref, tab, ps, fichas, proximas, season))
        except Exception as ex:
            print(f"[aviso] ficha de equipo {t}: {ex}")
        try:
            pages.append(coach_page(t, matches, fichas))
        except Exception as ex:
            print(f"[aviso] ficha de equipo {t}: {ex}")
    try:      # fichas cortas de los entrenadores que ya se fueron, con las que se enlaza desde «Sus entrenadores» (21/12/2026)
        pages.append(_eh0.fichas_pasadas(fichas, matches[matches.played].season.max()))
    except Exception as ex:
        print(f"[aviso] fichas de entrenadores pasados: {ex}")
    from . import report as R
    S = {t: (R.season_stats(t, today) or {}) for t in teams}
    order = sorted(teams, key=lambda t: S[t].get("pos", 99))
    _pg = "\n".join(pages)
    _ent = {}
    from . import entrenadores
    for t in teams:      # entrenador de la tarjeta (21/12/2026): solo si su ficha existe en el panel
        try:
            _n = nombre_entrenador((entrenadores.cargar().get(t) or {}).get("entrenador"))
            if _n and f"id='{ent_id(t)}'" in _pg:
                _ent[t] = _n
        except Exception:
            pass
    _salto = "".join(f"<a href='#tm-{tslug(t)}'>{crests.img(t, 30)}<span>{e(N.corto(t))}</span></a>" for t in order)
    view = (f"<nav class='tm-salto' aria-label='Ir a un equipo'><span class='tm-sh'>Ir a un equipo</span><div class='tm-sg'>{_salto}</div></nav>"
            "@@FICHAJES@@"
            f"<div class='tm-grid'>{''.join(_tarjeta(t, S[t], matches, season, today, _ent.get(t)) for t in order)}</div>")
    try:      # «Fichajes de invierno» (22/12/2026): entre la rejilla de escudos y las tarjetas; sin nada apuntado, nada
        from . import fichajes_ui
        view = view.replace("@@FICHAJES@@", fichajes_ui.equipos_html(order))
        pages.insert(0, fichajes_ui.recursos())
    except Exception as ex:
        print(f"[aviso] fichajes: {ex}")
    view = view.replace("@@FICHAJES@@", "")
    try:      # «Comparar dos equipos» y los estilos de los bloques nuevos (equipo_extra.py, 20/12/2026)
        from . import equipo_extra as _ee
        view += _ee.comparador_html(matches, T)
        pages.insert(0, _ee.recursos())
        from . import entrenador_partidos as _ep
        pages.insert(1, _ep.recursos())    # estilos y script de «Todos sus partidos» de la ficha de entrenador
        from . import entrenadores_historial as _eh
        pages.insert(2, _eh.recursos())    # estilos y script de «Sus entrenadores» (20/12/2026)
    except Exception as ex:
        print(f"[aviso] comparador de equipos: {ex}")
    return view, "\n".join(pages)



def _tarjeta(t: str, st: dict, matches: pd.DataFrame, season: str, hoy, entrenador: str | None = None) -> str:
    """Tarjeta de un equipo en la vista Equipos (formato «estadio», elegido el 9/12/2026): la foto de su campo con el
    puesto en etiqueta ámbar, el escudo a caballo entre foto y cuerpo, puntos, partidos, racha y próximo rival."""
    from . import crests, fotos
    from . import report as R
    fn = fotos.variante(t, 1)[0] if fotos.load().get(t) else ""
    ph = (f"<span class='ph ft' style=\"{fotos.estilo(fn, 1.88, 1.88)}--ft:url(fotos/{fn})\"></span>" if fn
          else f"<span class='ph' style='background:linear-gradient(135deg,{crests.color(t)},#0e1a26 80%)'></span>")
    m = matches[matches.season == season]
    pj = int((m.played & ((m.home == t) | (m.away == t))).sum())
    chips = R._form_chips(t, hoy, 'h')[0]      # el más reciente a la izquierda y resaltado, como en la lista de partidos (10/12/2026)
    # solo el color: la letra sale del cuadrito y queda, con el partido, en el title y en la etiqueta para lectores de pantalla
    chips = re.sub(r"(<i [^>]*?title='([^']*)'[^>]*)>[GEP]</i>", r"\1 role='img' aria-label='\2'></i>", chips)
    nx = m[~m.played & ((m.home == t) | (m.away == t))].sort_values("date").head(1)
    prox = ""
    if len(nx):
        r = nx.iloc[0]
        casa = r.home == t
        from .navegacion import _cuando
        dia = _cuando(r).split(" · ")[0]   # B26 (20/12/2026): con el día, como «Sigue a tu equipo»
        prox = f"<span class='nx'>Próximo: <b><a class='eq-lk' href='#{tslug(r.away if casa else r.home)}'>{e(N.corto(r.away if casa else r.home))}</a></b>{(' · ' + e(dia)) if dia else ''} · {'en casa' if casa else 'fuera'}</span>"
    pos = f"<span class='p'>{st['pos']}</span>" if st else ""
    cifras = f"<span class='m'><em>{st['pts']}</em> pts · {pj} PJ</span>" if st else ""
    # 21/12/2026: la tarjeta pasa a ser un bloque con un enlace que la cubre entera, para poder poner dentro el nombre
    # del entrenador como enlace propio (un enlace dentro de otro no vale)
    ent = (f"<span class='te'>Entrenador: <a class='en-a' href='#{ent_id(t)}'>{e(entrenador)}</a></span>" if entrenador else "")
    return (f"<div class='tm-c' id='tm-{tslug(t)}'>{ph}{pos}<span class='bd'>{crests.img(t, 64)}<a class='tm-go' href='#{tslug(t)}'><b>{N.doble(t)}</b></a>{cifras}"
            f"{f'<span class=fm>{chips}</span>' if chips else ''}{ent}{prox}</span></div>")


MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def _fecha_larga(d: str | None) -> str:
    try:
        t = pd.Timestamp(d)
        return f"{t.day} de {MESES[t.month - 1]} de {t.year}"
    except Exception:
        return ""


# nombre con el que se conoce al entrenador cuando Wikidata da el legal entero (10/12/2026)
CONOCIDO = {"Sergio Francisco Ramos": "Sergio Francisco", "Ferran Costa Pinazo": "Ferran Costa",
            "Francisco Javier García Pimienta": "García Pimienta", "José Rojo Martín": "Pacheta", "Raúl González Blanco": "Raúl",
            "Claudio Giráldez González": "Claudio Giráldez", "Antonio Hidalgo Morilla": "Antonio Hidalgo",
            "José Alberto López Menéndez": "José Alberto", "Luis García Fernández": "Luis García", "Borja Jiménez Sáez": "Borja Jiménez",
            "Josep Clotet Ruiz": "Josep Clotet", "Alberto González Fernández": "Alberto González", "Alfredo Álvarez Paredes": "Alfredo Álvarez"}


def nombre_entrenador(n: str | None) -> str:
    return CONOCIDO.get(str(n or "").strip(), str(n or "").strip())


LLEGADA = config.ROOT / "data" / "entrenadores_llegada.json"


_XG_PARTIDO = False   # el xG de la ficha sale de los partidos (el de Estadísticas), no de la narración


def _llegada(team: str, nom: str, desde: str | None) -> tuple[pd.Timestamp | None, str | None]:
    """Cuándo llegó y con qué precisión: «dia», «mes» o «año». Wikidata guarda las fechas sin día como el 1 del mes y las
    que solo tienen año como el 1 de enero: eso no es una fecha de llegada («desde el 1 de enero de 2026»)."""
    import json
    try:
        x = json.loads(LLEGADA.read_text(encoding="utf-8")).get(team) or {}
    except Exception:
        x = {}
    plano = lambda t: unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower().split()
    if x.get("desde") and set(plano(x.get("entrenador"))) <= set(plano(nom)):
        return pd.Timestamp(x["desde"]), ("mes" if len(str(x["desde"])) == 7 else "dia")   # «2025-11»: solo se sabe el mes
    if not desde:
        return None, None
    t = pd.Timestamp(desde)
    return t, ("dia" if t.day != 1 else "mes" if t.month != 1 else "año")


def ent_id(team: str) -> str:
    return "ent-" + tslug(team)


def coach_page(team: str, matches: pd.DataFrame, fichas: set) -> str:
    """Ficha del entrenador: quién es, cómo le va con el equipo desde que llegó (liga) y los banquillos que ha tenido."""
    from . import crests, entrenadores, caras
    from . import jugadores as J
    from . import report as R
    f = entrenadores.ficha(team)
    if not f:
        return ""
    b = f.get("bio") or {}
    nom = nombre_entrenador(f["entrenador"])
    today = pd.Timestamp.today().normalize()
    # cara (solo foto libre, con su autor y licencia) o el escudo
    cara = caras.data_uri(f"ent-{b['qid']}") if b.get("qid") else None
    cred = (caras.creditos().get(f"ent-{b.get('qid')}") or {}) if cara else {}
    fc = " · ".join(x for x in (cred.get("autor"), cred.get("lic")) if x)
    img = (f"<figure class='en-f'><img src='{cara}' alt='{e(nom)}' width='96' height='96'>"
           + (f"<figcaption>{e(fc)}</figcaption>" if fc else "") + "</figure>") if cara else crests.img(team, 72)
    datos = []
    from .jugadores import lugar as _lugar, lista_es as _lista
    if b.get("nac"):
        tn = pd.Timestamp(b["nac"])
        lugar = f" en {e(_lugar(b['lugar']))}" if _lugar(b.get("lugar")) else ""
        if (tn.month, tn.day) == (1, 1):   # solo el año (Wikidata lo guarda como 1 de enero): ni día ni edad exacta
            datos.append(f"Nació{lugar} en {tn.year}")
        else:
            edad = today.year - tn.year - ((today.month, today.day) < (tn.month, tn.day))   # el día del cumpleaños ya cuenta
            datos.append(f"Nació el {_fecha_larga(b['nac'])}{lugar} · {edad} años")
    desde, prec = _llegada(team, f["entrenador"], f.get("desde"))
    cuando = ("" if desde is None else f" desde el {_fecha_larga(str(desde.date()))}" if prec == "dia"
              else f" desde {MESES[desde.month - 1]} de {desde.year}" if prec == "mes" else f" desde {desde.year}")
    sub = f"Entrenador {e(N.del_(team))}{cuando}"
    # primera línea como en la ficha de jugador (19/12/2026): [escudo] CLUB · LIGA · [bandera] PAÍS; el club se pulsa
    from . import banderas as _bd
    pais_ = (b.get("paises") or [None])[0]
    nac_ = e(_lista(b["paises"][:2])) if b.get("paises") else ""
    bf_ = _bd.html(pais_) if pais_ else ""
    eq_linea = (f"<p class='jp-eq en-eq'><a class='jp-tl' href='#{tslug(team)}'>{crests.img(team, 22)}{e(N.oficial(team))}</a>"
                f"<span>{'Segunda' if config.SEGUNDA else 'Primera'}</span>"
                + (f"<span class='jp-nac'>{bf_}{nac_}</span>" if nac_ else "") + "</p>")
    head = (f"<header class='tm-h en-h' style='--c:{crests.color(team)}'>{img}<div class='tm-hi'>"
            f"{eq_linea}<h2>{e(nom)}</h2><p class='tm-meta'>{sub}</p>"
            + "".join(f"<p>{x}</p>" for x in datos) + f"</div>"
            f"<a class='tm-nx' href='#{tslug(team)}'><span class='tm-nx-l'>Su equipo</span>"
            f"<span class='tm-nx-m'>{crests.img(team, 34)}<b>{N.doble(team)}</b></span><span class='tm-nx-go'>Ver el equipo <i class='fl'>→</i></span></a></header>")
    out = [head]
    # › con el equipo desde que llegó (partidos de liga que tenemos). Sin fecha de llegada no se cuentan los partidos del club
    # (salían los 101 del Cádiz para Borja Jiménez); con la fecha sin día, solo lo que seguro es suyo
    m = matches[matches.played & ((matches.home == team) | (matches.away == team))].sort_values("date")
    titulo = None
    if desde is not None:
        hi = (desde if prec == "dia" else desde + pd.offsets.MonthEnd(0) if prec == "mes" else desde + pd.offsets.YearEnd(0))
        dentro = m[(m.date >= desde) & (m.date <= hi)] if prec != "dia" else m.iloc[:0]
        ini_t = m[m.season == m.season.max()].date.min() if len(m) else None
        if not len(dentro):                      # el día exacto, o un mes o un año en el que el equipo no jugó
            m = m[m.date > hi]
            # ¿están todos sus partidos? El primero tiene que llegar poco después de su llegada (un verano como mucho) y sin
            # huecos de más de una temporada en medio: si no, el equipo jugó en otra categoría (o antes de nuestros datos) y lo
            # que hay no es «desde que llegó» (Racing desde 2022, Sabadell desde 2025, Mallorca sí: llegó en junio y juega desde agosto)
            hueco = m.date.diff().dt.days.fillna(0)
            corte = hueco[hueco > 150].index
            if len(m) and (m.date.iloc[0] - desde).days <= 100 and not len(corte):
                titulo, nota = f"Con {N.el(team)} desde que llegó", ""
            elif len(m):
                if len(corte):
                    m = m.iloc[list(m.index).index(corte[-1]):]
                liga = "Segunda" if config.SEGUNDA else "Primera"
                cu = (f"el {desde.day} de {MESES[desde.month - 1]} de {desde.year}" if prec == "dia"
                      else f"en {MESES[desde.month - 1]} de {desde.year}" if prec == "mes" else f"en {desde.year}")
                titulo = f"Con {N.el(team)} " + ("esta temporada" if ini_t is not None and m.date.iloc[0] >= ini_t else f"en {liga}")
                nota = f"Llegó {cu}; aquí solo cuentan sus partidos de liga en {liga}."
        elif ini_t is not None and hi < ini_t:   # llegó antes de que empezara esta temporada: solo esta
            m = m[m.date >= ini_t]
            cu = f"en {MESES[desde.month - 1]} de {desde.year}" if prec == "mes" else f"en {desde.year}"
            titulo, nota = f"Con {N.el(team)} esta temporada", f"Llegó {cu}; sin el día exacto, aquí solo cuentan sus partidos de esta temporada."
    if titulo is None:
        m = m.iloc[:0]
    if len(m):
        seq, gf, gc = [], 0, 0
        for r in m.itertuples():
            a, c = (r.fthg, r.ftag) if r.home == team else (r.ftag, r.fthg)
            gf += int(a); gc += int(c)
            seq.append(("G" if a > c else "E" if a == c else "P", r))
        n = len(seq)
        g = sum(k == "G" for k, _ in seq); em = sum(k == "E" for k, _ in seq); pe = n - g - em
        ppp = (3 * g + em) / n
        def chip(k, r):
            riv = r.away if r.home == team else r.home
            a_, c_ = (r.fthg, r.ftag) if r.home == team else (r.ftag, r.fthg)
            res = f"{int(a_)}-{int(c_)}"            # el del equipo primero, como en «Sus partidos»
            sl = R.slug(r.match_id)
            href = f"#{sl}" if sl in fichas else (f"#{sl}-final" if f"{sl}-final" in fichas else f"#a/{urllib.parse.quote(r.match_id)}")
            return (f"<a class='en-p f{k}' href='{href}' title='{e(r.home)} {int(r.fthg)}-{int(r.ftag)} {e(r.away)}'>{crests.img(riv, 22)}"
                    f"<b>{res}</b><small>{'casa' if r.home == team else 'fuera'}</small></a>")
        ult = "".join(chip(k, r) for k, r in seq[-10:][::-1])
        w = lambda x: f"{100 * x / n:.1f}%"
        kp = (f"<div class='en-k4'><div><b>{n}</b><small>partidos</small></div><div><b>{f"{ppp:.2f}".replace(".", ",")}</b><small>puntos por partido</small></div>"
              f"<div><b>{gf}-{gc}</b><small>goles</small></div></div>"
              f"<div class='en-bar' role='img' aria-label='{g} victorias, {em} empates, {pe} derrotas'>"
              f"<i class='fG' style='width:{w(g)}'>{g or ''}</i><i class='fE' style='width:{w(em)}'>{em or ''}</i><i class='fP' style='width:{w(pe)}'>{pe or ''}</i></div>"
              f"<p class='en-ley'><span class='fG'></span>{g} {'victoria' if g == 1 else 'victorias'} <span class='fE'></span>{em} {'empate' if em == 1 else 'empates'} "
              f"<span class='fP'></span>{pe} {'derrota' if pe == 1 else 'derrotas'}</p>")
        try:      # todos sus partidos con el club de ahora, plegados y por temporada (entrenador_partidos.py, 20/12/2026)
            from . import entrenador_partidos as _ep
            todos = _ep.dd_actual(m, team, fichas)
        except Exception as ex:
            print(f"[aviso] partidos del entrenador {team}: {ex}"); todos = ""
        out.append(R._cap("", titulo, kp + f"<h4 class='en-h4'>Últimos partidos</h4><div class='en-ps'>{ult}</div>" + todos
                          + (f"<p class='note'>{e(nota)}</p>" if nota else "")))
        tot_act = (n, 3 * g + em)
    elif desde is not None and titulo is None:
        # C29 (20/12/2026): un entrenador que aún no ha dirigido a su equipo (Coudet en el Elche) enseña su debut, sacado del calendario
        try:
            pend = matches[(~matches.played.astype(bool)) & ((matches.home == team) | (matches.away == team)) & (matches.date >= desde)].sort_values("date")
            if len(pend):
                r = pend.iloc[0]
                casa = r.home == team
                riv = r.away if casa else r.home
                d_ = pd.Timestamp(r.date)
                cuando_ = f"{('lun', 'mar', 'mié', 'jue', 'vie', 'sáb', 'dom')[d_.weekday()]} {d_.day} {MESES[d_.month - 1][:3]}"
                lk_ = lambda t: f"<a class='pl' href='#{tslug(riv)}'>{e(t)}</a>"
                frase = (f"Debuta el {cuando_} en casa, contra {lk_(N.el(riv))}." if casa else f"Debuta el {cuando_} en el campo {lk_(N.del_(riv))}.")
                sl = R.slug(r.match_id)
                if sl in fichas:
                    frase += f" <a class='pl' href='#{sl}'>Ver el partido</a>"
                out.append(R._cap("", "Su debut", f"<p class='en-tot'>{frase}</p>"))
        except Exception as ex:
            print(f"[aviso] debut del entrenador {team}: {ex}")
    # › trayectoria en los banquillos (Wikidata)
    cl = [c for c in (b.get("clubes") or []) if c.get("club") and (c.get("ini") or c.get("fin"))
          and not re.fullmatch(r"Q\d+", c["club"]) and not c["club"].startswith(("Anexo:", "Temporada "))]
    # la etapa de ahora, si Wikidata aún no la tiene y sabemos cuándo llegó (Ferran Costa en el Sabadell, Lobera en su vuelta al Ceuta)
    # y si Wikidata la tiene con otro año (Carles Manso: «2026 – hoy» cuando llegó en noviembre de 2025), manda la fecha con fuente
    if desde is not None:
        # 13/12/2026: también si coincide el año pero tenemos el día o el mes con fuente (Mourinho: «desde el 11 de junio» en la
        # cabecera y «Desde enero de 2026» en la trayectoria, porque Wikidata lo guarda como 1 de enero)
        cl = [{**c, "ini": str(desde.date())} if not c.get("fin") and J._mismo(c["club"], team) and (
                  (c.get("ini") or "")[:4] != str(desde.year) or (prec in ("dia", "mes") and (c.get("ini") or "")[:10] != str(desde.date())))
              else c for c in cl]
    if desde is not None and not any(not c.get("fin") and J._mismo(c["club"], team) for c in cl):
        cl.insert(0, {"club": team, "ini": str(desde.date()), "fin": None})   # la lista va de la etapa más reciente a la más antigua
    es_ep: dict = {}
    try:      # P24 (21/12/2026): las cifras de sus otras etapas en Primera y Segunda van dentro de cada etapa de la trayectoria
        from . import entrenador_partidos as _ep
        es_l = _ep.etapas(cl, team, fichas, matches[matches.played].season.max())
        es_ep = {x["i"]: x for x in es_l}
        tot_ep = _ep.total_html(es_l, locals().get("tot_act", (0, 0)))
    except Exception as ex:
        print(f"[aviso] otros banquillos de {team}: {ex}")
        tot_ep = ""
    if cl:
        # formato «Recorrido», como «De dónde viene» de los jugadores (aprobado por el usuario el 11/12/2026): una etapa por
        # banquillo, de la de ahora a la más antigua, con el año en grande, el escudo (o una placa con las siglas), la etiqueta
        # «Ahora» o «Filial» y lo que duró con su barra
        MES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]

        def _fecha(s):
            try:
                return pd.Timestamp(s) if s and len(s) >= 7 else None
            except Exception:
                return None

        def _hasta(c):      # sin fecha de salida solo llega hasta hoy el club de ahora (Carrión, «Córdoba · 10 años», 27/12/2026)
            return _fecha(c["fin"]) if c.get("fin") else today if J._mismo(c["club"], team) else None

        def _meses(c):
            a_, b_ = _fecha(c.get("ini")), _hasta(c)
            return max(1, round((b_ - a_).days / 30.44)) if a_ is not None and b_ is not None and b_ >= a_ else None

        def _dias(c):
            a_, b_ = _fecha(c.get("ini")), _hasta(c)
            return (b_ - a_).days if a_ is not None and b_ is not None and b_ >= a_ else None

        def _dura(m):
            an, me = divmod(m, 12)
            bits = ([f"<span><b>{an}</b> {'año' if an == 1 else 'años'}</span>"] if an else []) + \
                   ([f"<span><b>{me}</b> {'mes' if me == 1 else 'meses'}</span>"] if me else [])
            return "".join(bits)

        mx = max([_meses(c) or 0 for c in cl] + [1])
        li = []
        for i, c in enumerate(cl):
            ini, fin = c.get("ini"), c.get("fin")
            a = ini[:4] if ini else ""
            # abierta en Wikidata pero en otro club que el de ahora (Ferran Costa, «2024 – hoy FC Andorra» entrenando al Sabadell):
            # no es «hoy», solo se sabe cuándo empezó
            ahora = not fin and J._mismo(c["club"], team)
            z = "hoy" if ahora else (fin[:4] if fin else "")
            fil = bool(J._FIL.search(J._limpio(c["club"]))) and not ahora
            k = crests.club(c["club"])
            px = 52 if ahora else 40
            nom = J.nombre_club(c["club"])
            ms = re.match(r"^Selecci[oó]n (?:de |del )?(.+?)(?: sub-\d+)?$", nom)        # una selección: su bandera
            from . import banderas as _bd
            fl = _bd.html(ms[1]) if ms else ""
            cr = (crests.img(k[0], px) if k and k[0] else
                  f"<span class='flag' style='--h:{int(px * .6)}px;width:{px}px;display:inline-grid;place-items:center'>{fl}</span>" if fl else
                  f"<span class='jp-bdg' style='--s:{px}px' aria-hidden='true'><b>{e(J.sigla(J._limpio(c['club'])))}</b></span>")
            fi = _fecha(ini)
            sub = (f"Desde {MES[fi.month - 1]} de {fi.year}" if ahora and fi is not None and len(ini) >= 10 else
                   "En el filial" if fil else "")
            m = _meses(c)
            dd_ = _dias(c)
            # con menos de un mes no se dice «1 mes» (Coudet, el día que llega): «desde hoy» o los días que lleva (21/12/2026)
            corta = ("<span>desde hoy</span>" if dd_ == 0 and ahora else f"<span><b>{max(dd_, 1)}</b> {'día' if dd_ <= 1 else 'días'}</span>") if dd_ is not None and dd_ < 30 else ""
            tag = "hoy" if ahora else ("fil" if fil else "")
            li.append(f"<li class='jp-rc{(' jp-rc-' + tag) if tag else ''}' style='--i:{i}'><div class='jp-rc-y'><b>{a}</b><span>{z if z != a else ''}</span></div>"
                      f"<div class='jp-rc-c'>{cr}<div class='jp-rc-t'><p class='jp-rc-n'><b>{e(nom)}</b>"
                      + (f"<em class='jp-tag jp-tag-{tag}'>{'Ahora' if ahora else 'Filial'}</em>" if tag else "") + "</p>"
                      + (f"<p class='jp-rc-s'>{sub}</p>" if sub else "")
                      + (f"<p class='jp-rc-k'>{corta or _dura(m)}</p><i class='jp-rc-bar' style='--w:{m / mx:.3f}'></i>" if m else "")
                      + (_ep.cifras_etapa(es_ep[i]) if i in es_ep else "")
                      + "</div></div></li>")
        out.append(R._cap("", "Su trayectoria en los banquillos",
                          f"{tot_ep}<ol class='jp-rcs'>{''.join(li)}</ol><p class='note'>La barra marca lo que duró cada etapa."
                          + (f" {e(_ep.NOTA_ETAPAS)}" if es_ep else "") + "</p>"))
    return (f"<section class='detail team coach' id='{ent_id(team)}' hidden><a class='back' href='#{tslug(team)}'>← Volver {e(N.al(team))}</a>"
            + "".join(out) + "</section>")


CSS = """
.tm-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 250px), 1fr)); gap: 16px; }
.tm-c { display: grid; grid-template-rows: auto 1fr; position: relative; overflow: hidden; background: var(--surface); color: var(--fg); text-decoration: none; min-width: 0;
  box-shadow: 0 1px 0 rgba(18,38,58,.08), 0 12px 24px -18px rgba(18,38,58,.5); }
.tm-c .ph { display: block; aspect-ratio: 16 / 8.5; position: relative; overflow: hidden; border-bottom: 4px solid #f0b23e; isolation: isolate; }
.tm-c .ph.ft::before { content: ""; position: absolute; inset: 0; z-index: -2; background-image: var(--ft); background-repeat: no-repeat;
  background-size: var(--bs, cover); background-position: var(--bp, center); filter: saturate(1.2) contrast(1.07) brightness(1.05); transition: transform .5s ease; }
.tm-c:hover .ph.ft::before { transform: scale(1.05); }
.tm-c .ph::after { content: ""; position: absolute; inset: 0; z-index: -1; background: linear-gradient(180deg, rgba(8,18,30,.35), transparent 35%, transparent 60%, rgba(8,18,30,.5)); }
.tm-c .p { pointer-events: none; position: absolute; left: 12px; top: 10px; z-index: 2; background: #f0b23e; color: #12263a; font: 400 18px/1 var(--titular); padding: 5px 9px; transform: skewX(-10deg); }
.tm-c .bd { display: grid; gap: 6px; padding: 12px 14px 14px; position: relative; justify-items: start; align-content: start; }   /* 21/12/2026: el hueco de más va abajo, no entre foto y título: los títulos de una fila quedan alineados */
.tm-c .bd > .cr { pointer-events: none; position: absolute; z-index: 2; right: 14px; top: -38px; filter: drop-shadow(0 6px 10px rgba(0,0,0,.45)); transition: transform .25s; }
.tm-c:hover .bd > .cr { transform: scale(1.1) rotate(-4deg); }
.tm-c .bd > a.tm-go { color: inherit; text-decoration: none; padding-right: 70px; }
.tm-c .tm-go::after { content: ""; position: absolute; inset: -330px 0 0 0; z-index: 1; }
.tm-c .tm-go:focus-visible { outline: none; }
.tm-c .tm-go:focus-visible::after { outline: 2px solid #f0b23e; outline-offset: -3px; }
.tm-c .te { font-size: 12.5px; color: var(--muted); position: relative; z-index: 2; }
.tm-c .te a.en-a { color: #12263a; font-weight: 700; text-decoration: none; padding: 2px 3px; margin: -2px -3px; transition: background-color .15s; }
.tm-c .te a.en-a:hover { background: rgba(240,178,62,.28); text-decoration: none; }
.tm-c .bd > b, .tm-c .bd > a.tm-go > b { font: 400 21px/1.05 var(--titular); text-transform: uppercase; color: #12263a; letter-spacing: .01em; }
.tm-c .bd > b { padding-right: 70px; }
.tm-c .m { font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--muted); }
.tm-c .m em { font: 400 22px var(--titular); font-style: normal; color: #12263a; letter-spacing: 0; }
.tm-c .fm i { width: 16px; height: 16px; line-height: 16px; border-radius: 2px; font-size: 0; color: transparent; }
.tm-c .fm { display: inline-flex; align-items: center; gap: 3px; }
.tm-c .fm i.ult { width: 20px; height: 20px; line-height: 20px; margin-right: 3px; box-shadow: 0 0 0 2px #fff, 0 0 0 3.5px var(--navy); }
.tm-c .nx { font-size: 12.5px; color: var(--muted); border-top: 1px solid var(--line); padding-top: 7px; margin-top: 2px; justify-self: stretch; }
.tm-c .nx b { color: var(--fg); font-weight: 600; }
/* «Ir a un equipo» (21/12/2026): solo en el móvil, la misma rejilla de escudos que los desplegables nuevos */
.tm-salto { display: none; }
@media (max-width: 760px) {
  .tm-salto { display: block; background: #fff; box-shadow: 0 1px 0 rgba(18,38,58,.08), 0 12px 24px -18px rgba(18,38,58,.5); padding: 12px; margin: 0 0 16px; }
  .tm-sh { display: block; font: 700 11px var(--display, sans-serif); letter-spacing: .14em; text-transform: uppercase; color: #5a6673; margin-bottom: 10px; }
  .tm-sg { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px; }
  .tm-sg a { background: #f3f6fa; padding: 8px 2px; min-height: 74px; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 5px;
    font: 600 11.5px/1.15 var(--display, sans-serif); color: #14212e; text-align: center; text-decoration: none; min-width: 0; overflow-wrap: anywhere; transition: background-color .15s; }
  .tm-sg a:hover, .tm-sg a:active { background: #e6edf5; text-decoration: none; }
  .tm-sg a:focus-visible { outline: 2px solid #f0b23e; outline-offset: 1px; }
  .tm-c { scroll-margin-top: 70px; }
}
@media (prefers-reduced-motion: reduce) { .tm-c .ph.ft::before, .tm-c .bd > .cr { transition: none; } }
.tm-h { display: flex; gap: 16px; align-items: center; padding: 18px 20px; background: var(--navy); color: #fff; border-radius: 10px;
  border-bottom: 5px solid var(--c); margin-bottom: 14px; }
.tm-h h2 { margin: 0; font: 700 26px var(--display); color: #fff; } .tm-h p { margin: 2px 0 6px; color: var(--navy-ink); }
.tm-h.ft { position: relative; isolation: isolate; overflow: hidden; min-height: 150px; } .tm-h.ft p { color: #e3eaf2; }
.tm-h.ft::before { content: ""; position: absolute; inset: 0; z-index: -2; background-image: var(--ft); background-repeat: no-repeat; background-size: var(--bs, cover);
  background-position: var(--bp, center); filter: saturate(1.2) contrast(1.07) brightness(1.05); }
.tm-h.ft::after { content: ""; position: absolute; inset: 0; z-index: -1; background: linear-gradient(90deg, rgba(8,16,28,.9) 0%, rgba(8,16,28,.62) 38%, rgba(8,16,28,.12) 72%, rgba(8,16,28,.3) 100%); }
.tm-h.ft h2, .tm-h.ft p { text-shadow: 0 1px 2px rgba(0,0,0,.8); }
/* en el móvil la foto va arriba, viva, y se funde en el azul marino donde empieza el texto (10/12/2026: con el velo
   oscuro sobre toda la cabecera las fotos no se veían) */
@media (max-width: 760px) { .tm-h.ft::before { bottom: auto; height: 50%; background-size: var(--bsm, cover); background-position: var(--bpm, center); }
  .tm-h.ft::after { background: linear-gradient(180deg, rgba(8,16,28,.1) 0%, rgba(8,16,28,.3) 26%, rgba(18,38,58,.88) 44%, var(--navy) 52%); } }
.tm-hi { flex: 1; min-width: 0; } .tm-h .tm-meta { margin: 2px 0 4px; color: #fff; font-size: 14px; } .tm-h .tm-meta b { font-weight: 600; }
.tm-h .fm { display: inline-flex; align-items: center; gap: 3px; }
.tm-h .fm i { display: block; width: 14px; height: 14px; border-radius: 2px; font-size: 0; color: transparent; }
.tm-h .fm i.fG { background: #3a9a63; } .tm-h .fm i.fE { background: #a3afbb; } .tm-h .fm i.fP { background: #c8473b; }
.tm-h .fm i.ult { width: 18px; height: 18px; margin-right: 3px; box-shadow: 0 0 0 2px var(--navy), 0 0 0 3.5px #fff; }
.tm-meta a.en-a, .tm-h a.en-a { border-bottom: 0; text-decoration: none; }
.tm-nx { display: grid; gap: 4px; min-width: 230px; padding: 12px 14px; background: rgba(255,255,255,.08); border: 1px solid rgba(255,255,255,.25);
  color: #fff; text-decoration: none; transition: background .15s; } .tm-nx:hover { background: rgba(255,255,255,.16); }
.tm-h.ft .tm-nx { background: rgba(10,20,32,.72); } .tm-h.ft .tm-nx:hover { background: rgba(10,20,32,.88); }
.tm-nx-l { font: 700 11px var(--display); text-transform: uppercase; letter-spacing: .06em; opacity: .75; }
.tm-nx-m { display: flex; align-items: center; gap: 10px; } .tm-nx-m b { font: 700 18px var(--display); }
.tm-nx-d { font-size: 13px; display: inline-flex; align-items: center; gap: 6px; } .tm-nx-go { font: 700 12.5px var(--display); color: #fff; } .tm-h .tm-nx-go i.fl { color: #f0b23e; font-style: normal; }
.ld-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 10px; margin-bottom: 8px; }
.ld { display: flex; gap: 12px; align-items: center; padding: 12px; background: var(--surface); border: 1px solid var(--line); border-top: 3px solid var(--navy); color: var(--fg); text-decoration: none; }
.ld { position: relative; } .ld-a { color: inherit; text-decoration: none; } .ld-a::after { content: ""; position: absolute; inset: 0; }
.ld-o a { position: relative; z-index: 2; color: inherit; text-decoration: none; border-radius: 3px; }
.ld-o a:hover, .ld-o a:focus-visible { background: #fdf0d3; }
.ld-n { display: grid; justify-items: center; width: 72px; flex: none; box-sizing: border-box; padding-right: 12px; border-right: 1px solid var(--line); }
.ld-n b { font: 700 32px/1 var(--display); color: var(--navy); } .ld-n small { font-size: 11px; color: var(--muted); }
.flag { font-family: 'Noto Color Emoji', 'Apple Color Emoji', 'Segoe UI Emoji', sans-serif; font-size: 18px; line-height: 1; flex: none; width: 24px; text-align: center; }
.ld-t .flag { font-size: 15px; width: auto; margin-right: 6px; } .ld-t .flag:empty { display: inline-block; width: 20px; height: 15px; vertical-align: middle; }   /* sin bandera, un hueco del mismo ancho (21/12/2026) */ .flag .bdr { --h: 15px; } .pj .flag .bdr { --h: 16px; }
.ld-t { display: grid; min-width: 0; } .ld-t small { font: 700 11px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--muted); }
.ld-t b { font: 700 16px var(--display); white-space: normal; overflow-wrap: anywhere; } .ld-t em { font: 700 14px var(--display); font-style: normal; color: var(--navy); }
.ld-o { font-size: 12px; color: var(--muted); }
.en-h .en-f { margin: 0; flex: none; display: grid; justify-items: center; gap: 3px; }
.en-h .en-f img { width: 96px; height: 96px; border-radius: 50%; object-fit: cover; box-shadow: 0 0 0 3px var(--c), 0 0 0 5px rgba(255,255,255,.85); }
.en-h .en-f figcaption { font-size: 10px; opacity: .6; max-width: 120px; text-align: center; line-height: 1.2; }
.en-h .en-k { margin: 0 0 4px; font: 700 11px var(--display); text-transform: uppercase; letter-spacing: .08em; opacity: .7; }   /* 13/12/2026: la tilde de «JOSÉ» pisaba el rótulo en el móvil */
.en-h h2 { line-height: 1.15; padding-top: .08em; }
.en-k4 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; margin-bottom: 12px; }
.en-k4 div { display: grid; padding: 10px 12px; background: #fff; border: 0; border-top: 3px solid var(--navy); box-shadow: 0 1px 0 rgba(18,38,58,.08), 0 12px 24px -18px rgba(18,38,58,.5); }   /* 21/12/2026: blanco con sombra, sin borde fino */
.en-k4 b { font: 700 26px/1.1 var(--display); color: var(--navy); } .en-k4 small { color: var(--muted); font-size: 12px; text-align: left; }
.en-bar { display: flex; height: 26px; gap: 2px; border-radius: 5px; overflow: hidden; }
.en-bar i { display: grid; place-items: center; font: 700 12.5px var(--display); font-style: normal; color: #fff; min-width: 0; }
.en-bar i.fE { background: #9aa6b2; }
.en-ley { display: flex; flex-wrap: wrap; gap: 4px 12px; align-items: center; font-size: 13px; color: var(--muted); margin: 6px 0 0; }
.en-ley span { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: -6px; } .en-ley span.fE { background: #9aa6b2; }
.en-h4 { margin: 16px 0 8px; font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .06em; color: var(--muted); }
.en-ps { display: grid; grid-template-columns: repeat(auto-fill, minmax(78px, 1fr)); gap: 6px; }
.en-p { display: grid; justify-items: center; gap: 2px; padding: 8px 4px 6px; background: #fff; border: 0; border-radius: 2px; box-shadow: 0 1px 3px rgba(18,38,58,.14), 0 1px 1px rgba(18,38,58,.06); border-bottom: 3px solid;
  color: var(--fg); text-decoration: none; transition: transform .15s; } .en-p:hover { transform: translateY(-2px); }
.en-p.fG { border-bottom-color: var(--good); } .en-p.fE { border-bottom-color: #9aa6b2; } .en-p.fP { border-bottom-color: var(--bad); }
.en-p b { font: 700 15px var(--display); } .en-p small { font-size: 11px; color: var(--muted); }
.en-tr { list-style: none; margin: 0; padding: 0; display: grid; gap: 2px; }
.en-tr li { display: grid; grid-template-columns: 96px minmax(0, 1fr) minmax(80px, 34%); gap: 10px; align-items: center; padding: 7px 0; border-bottom: 1px solid var(--line); }
.en-tr li.now b { color: var(--navy); } .en-tr li.now .en-y { color: var(--navy); font-weight: 700; }
.en-y { font: 600 13px var(--display); color: var(--muted); } .en-tr b { font-weight: 600; font-size: 14px; }
.en-tl { position: relative; height: 8px; background: rgba(0,0,0,.06); border-radius: 4px; }
.en-tl i { position: absolute; top: 0; bottom: 0; background: var(--navy); border-radius: 4px; opacity: .55; } .en-tr li.now .en-tl i { opacity: 1; background: var(--good); }
@media (max-width: 760px) { .en-tr li { grid-template-columns: 82px minmax(0, 1fr); } .en-tl { display: none; }
  .en-h .en-f img { width: 72px; height: 72px; } .en-k4 b { font-size: 21px; } }
.pl-gh { margin: 16px 0 8px; }
.pj-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 6px; }
.pj { display: flex; gap: 10px; align-items: center; padding: 8px 10px; border: 1px solid var(--line); background: var(--surface); color: var(--fg); text-decoration: none; }
.pj:hover { border-color: var(--navy); }
.pj-t { display: grid; min-width: 0; } .pj-t b { font: 600 14px var(--body); white-space: normal; overflow-wrap: anywhere; } .pj-t small { font-size: 12px; color: var(--muted); }
.cp-g { display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 12px; margin: 0 0 18px; }
.cp { background: var(--card, #fff); border: 1px solid var(--line); border-top: 3px solid var(--navy); padding: 12px 14px; display: grid; gap: 4px; align-content: start; min-width: 0; }
.cp.cp-si { border-top-color: var(--good); } .cp.cp-no { border-top-color: var(--bad); }
.cp-c { font: 700 11px var(--display); text-transform: uppercase; letter-spacing: .06em; color: var(--muted); }
.cp-e { font: 700 20px var(--display); color: var(--navy); } .cp.cp-no .cp-e { color: var(--bad); } .cp.cp-si .cp-e { color: var(--good); }
.cp-d { font-size: 13px; color: var(--fg); }
.cp-l { list-style: none; margin: 6px 0 0; padding: 0; display: grid; gap: 3px; }
.cp-l li { margin: 0 !important; display: grid; grid-template-columns: 16px minmax(0, 1fr) auto auto; gap: 6px; align-items: center; font-size: 12.5px; padding: 3px 6px; border-left: 3px solid #9aa6b2; background: #f6f8fa; }
.cp-l li.cp-G { border-left-color: var(--good); } .cp-l li.cp-P { border-left-color: var(--bad); }
.cp-rec { grid-template-columns: repeat(3, 1fr); } .cp-rec li { display: block; text-align: center; font: 700 13px var(--display); }
.cp-rec li:nth-child(1) { border-left-color: var(--good); } .cp-rec li:nth-child(3) { border-left-color: var(--bad); }
.cp-l .cp-v { color: var(--navy); display: inline-flex; } .cp-l .cp-r { display: inline-flex; align-items: center; gap: 5px; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.cp-l b { font: 700 13px var(--display); white-space: nowrap; } .cp-l small { color: var(--muted); font-size: 11px; white-space: nowrap; }
/* móvil: el rival largo («Gimnástica Torrelavega») pasa a dos líneas en vez de cortarse */
@media (max-width: 760px) { .cp-l .cp-r { white-space: normal; overflow-wrap: break-word; hyphens: manual; line-height: 1.25; } .cp-l .cp-r > * { flex: none; } }
.tm-v { color: var(--navy); white-space: nowrap; } .tm-v .ico { margin-right: 6px; } .tm-v span { font-size: 13px; color: var(--muted); }
.tm-res { text-align: right; white-space: nowrap; }
.rs { display: inline-block; min-width: 72px; text-align: center; padding: 3px 8px; font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .03em; }
.rs-G { background: #e3f4e8; color: #1b6b35; } .rs-E { background: #eceff3; color: #4b5866; } .rs-P { background: #fde4e4; color: #a01818; }
.rs-n { background: transparent; color: var(--muted); font-weight: 500; text-transform: none; }
.rs-m { display: inline-block; min-width: 44px; margin-left: 8px; font: 700 15px var(--display); text-align: center; }
.w-s { display: none; }
.tm-t tr.mr-G td:first-child { box-shadow: inset 3px 0 0 var(--good); } .tm-t tr.mr-P td:first-child { box-shadow: inset 3px 0 0 var(--bad); }
.tm-t tr.mr-E td:first-child { box-shadow: inset 3px 0 0 #9aa6b2; }
/* ficha de jugador (9/12/2026, por la noche): cabecera grande, anillo de minutos, cifras y partidos en tarjetas */
.jp-h { position: relative; isolation: isolate; overflow: hidden; display: grid; grid-template-columns: auto minmax(0, 1fr) auto; gap: 22px; align-items: center; padding: 26px 28px;
  border-radius: 0; color: #fff; background: radial-gradient(120% 140% at 100% 0, color-mix(in srgb, var(--c) 55%, #12263a) 0%, #12263a 58%, #0b1826 100%); border: 0; box-shadow: inset 0 -3px 0 #f0b23e; }
.jp-h::before { content: ""; position: absolute; inset: 0; z-index: -1; opacity: .6;
  background-image: linear-gradient(rgba(241,230,208,.06) 1px, transparent 1px), linear-gradient(90deg, rgba(241,230,208,.06) 1px, transparent 1px); background-size: 36px 36px; }
.jp-ph { width: 150px; height: 150px; display: grid; place-items: center; border-radius: 50% !important; background: rgba(255,255,255,.08); box-shadow: 0 0 0 4px var(--c), 0 0 0 8px rgba(255,255,255,.12); overflow: hidden; }
a.jp-ph { transition: transform .16s ease; } a.jp-ph:hover { transform: scale(1.05); }
.jp-ph img { width: 100%; height: 100%; object-fit: cover; border-radius: 50% !important; }
.jp-eq { margin: 0 0 6px; display: flex; flex-wrap: wrap; align-items: center; gap: 10px; font: 700 13px var(--display); letter-spacing: .08em; text-transform: uppercase; color: #cfd8e2; }
.en-h a.jp-tl:hover, .en-h a.jp-tl:focus-visible { background: rgba(255,255,255,.2); box-shadow: 0 0 0 3px rgba(255,255,255,.2); } .en-eq { color: #cfd8e2; }
.jp-nac { display: inline-flex; align-items: center; gap: 7px; min-width: 0; } .jp-eq .bdr { --h: 22px; } .jp-eq { position: relative; z-index: 1; }   /* por encima del nombre grande, que se solapa con su caja y se llevaba el clic */
/* menú de apartados de la ficha de jugador (19/12/2026): como la barra de pestañas de la página */
.jp-nav { position: sticky; top: var(--ab-h, 0px); z-index: 15; display: flex; overflow-x: auto; scrollbar-width: none; background: #1b3550; box-shadow: 0 10px 18px -14px rgba(8,18,30,.7); margin-top: 0; }
.jp-nav::-webkit-scrollbar { display: none; }
.jp-nav button { position: relative; flex: none; display: flex; align-items: center; min-height: 46px; padding: 0 15px; border: 0; background: none; cursor: pointer; white-space: nowrap;
  font: 700 12.5px var(--display); letter-spacing: .12em; text-transform: uppercase; color: #b3c1d0; transition: color .15s, background-color .15s; }
.jp-nav button::after { content: ""; position: absolute; left: 15px; right: 15px; bottom: 7px; height: 3px; background: #f0b23e; transform: skewX(-24deg) scaleX(0); transition: transform .2s; }
.jp-nav button:hover { color: #fff; background: rgba(255,255,255,.06); }
.jp-nav button.on { color: #fff; } .jp-nav button.on::after { transform: skewX(-24deg) scaleX(1); }
.jp-nav button:focus-visible { outline: 2px solid #f0b23e; outline-offset: -2px; }
.jp-sec { scroll-margin-top: calc(var(--ab-h, 0px) + 58px); }   /* altura de la barra y del propio menú, y un respiro */
@media (max-width: 760px) { .jp-nav { margin-inline: -16px; padding-inline: 4px; }   /* a todo el ancho, como la barra de arriba */
  .jp-nav button { min-height: 44px; padding: 0 12px; letter-spacing: .08em; } .jp-nav button::after { left: 12px; right: 12px; }
  .jp-nav.mas { -webkit-mask-image: linear-gradient(90deg, #000 calc(100% - 36px), transparent); mask-image: linear-gradient(90deg, #000 calc(100% - 36px), transparent); }
  .jp-nav.mas-i { -webkit-mask-image: linear-gradient(270deg, #000 calc(100% - 36px), transparent); mask-image: linear-gradient(270deg, #000 calc(100% - 36px), transparent); }
  .jp-nav.mas.mas-i { -webkit-mask-image: linear-gradient(90deg, transparent, #000 36px, #000 calc(100% - 36px), transparent); mask-image: linear-gradient(90deg, transparent, #000 36px, #000 calc(100% - 36px), transparent); } }
@media (prefers-reduced-motion: reduce) { .jp-nav button, .jp-nav button::after { transition: none; } }
.jp-tl { display: inline-flex; align-items: center; gap: 7px; color: inherit; text-decoration: none; min-width: 0; } a.jp-tl { border-radius: 3px; transition: background-color .15s, box-shadow .15s; }
a.jp-tl:hover, a.jp-tl:focus-visible { background: rgba(18,38,58,.09); box-shadow: 0 0 0 3px rgba(18,38,58,.09); }
.jp-h a.jp-tl:hover, .jp-h a.jp-tl:focus-visible { background: rgba(255,255,255,.2); box-shadow: 0 0 0 3px rgba(255,255,255,.2); }
.jp-n { margin: 0; font: 400 clamp(34px, 6vw, 72px)/.92 "Anton", var(--display) !important; text-transform: uppercase; letter-spacing: .01em; color: #fff; overflow-wrap: anywhere; }
.jp-ch { margin: 12px 0 0; display: flex; flex-wrap: wrap; gap: 6px; } .jp-ch span { padding: 5px 10px; border: 0; border-radius: 2px !important; background: rgba(255,255,255,.10); font: 600 12px var(--display); letter-spacing: .04em; text-transform: uppercase; color: #e3e9ef; }
.jp-ring { position: relative; width: 132px; display: grid; justify-items: center; gap: 6px; text-align: center; } .jp-ring svg { width: 116px; height: 116px; transform: rotate(-90deg); }
.jp-r0, .jp-r1 { fill: none; stroke-width: 11; } .jp-r0 { stroke: rgba(255,255,255,.14); } .jp-r1 { stroke: #f0b23e; stroke-linecap: round; animation: jp-gira 1s ease-out both; }
@keyframes jp-gira { from { stroke-dasharray: 0 100; } }
.jp-ring b { position: absolute; top: 38px; left: 0; right: 0; font: 400 34px/1 "Anton", var(--display); color: #fff; } .jp-ring b small { font-size: 16px; margin-left: 1px; }
.jp-ring span { font-size: 11.5px; line-height: 1.25; color: #cfd8e2; }
.jp-kp { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 10px; margin: 12px 0 14px; }
.jp-kp7 { grid-template-columns: repeat(7, minmax(0, 1fr)); } .jp-k-ge .jp-ge-p { font-style: normal; background: #f0b23e; color: #12263a; font-weight: 700; padding: 2px 6px; }   /* goles evitados: el puesto en etiqueta ámbar */
.jp-k1 { display: grid; align-content: start; gap: 2px; padding: 14px 14px 12px; border: 1px solid var(--line); border-top: 3px solid var(--accent); border-radius: 10px; background: var(--surface); }
.jp-k1 b { font: 400 clamp(28px, 3.4vw, 42px)/1 "Anton", var(--display); color: var(--fg); } .jp-k1 span { font: 700 11.5px var(--display); letter-spacing: .06em; text-transform: uppercase; color: var(--muted); }
.jp-k1 small { font-size: 11.5px; color: var(--muted); }
.jp-nt { display: inline-flex; align-items: center; gap: 8px; margin: 10px 0 0; padding: 5px 12px 5px 5px; border-radius: 2px; background: rgba(255,255,255,.12); }
.jp-nt b { display: grid; place-items: center; min-width: 44px; height: 34px; padding: 0 6px; border-radius: 2px; font: 400 21px/1 "Anton", var(--display); color: #fff; background: #33415c; }
.jp-nt.hi b { background: #1b7f45; } .jp-nt.lo b { background: #b3261e; }
.jp-nt span { color: #f1e6d0; font: 700 11px/1.15 var(--display); letter-spacing: .06em; text-transform: uppercase; } .jp-nt small { font-weight: 400; letter-spacing: 0; text-transform: none; opacity: .8; }
.jp-mn { display: inline-block; margin-right: 6px; padding: 1px 6px; border-radius: 2px; font: 700 12px var(--display); font-style: normal; color: #fff; background: #33415c; } .jp-mn.hi { background: #1b7f45; } .jp-mn.lo { background: #b3261e; }   /* W7 */
.jp-ms-g { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(300px, 100%), 1fr)); gap: 10px; }
.jp-m { display: grid; gap: 6px; padding: 12px 14px; border: 1px solid var(--line); border-left: 4px solid var(--draw); border-radius: 10px; background: var(--surface-2); color: var(--fg); text-decoration: none;
  transition: transform .16s ease, border-color .16s ease; } .jp-m:hover { transform: translateY(-3px); border-color: var(--accent); }
.jp-m { position: relative; } .jp-mgo { position: absolute; inset: 0; z-index: 1; border-radius: inherit; } .jp-mgo:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.jp-m .jp-tl { position: relative; z-index: 2; } .jp-mr a.jp-tl { min-width: 0; max-width: 100%; }
.jp-rc-l { flex: none; display: inline-flex; border-radius: 6px; transition: transform .16s ease; } .jp-rc-l:hover { transform: scale(1.06); }
.jp-rc-hoy a.jp-tl:hover, .jp-rc-hoy a.jp-tl:focus-visible { background: rgba(255,255,255,.2); box-shadow: 0 0 0 3px rgba(255,255,255,.2); }
.fe-vs-h a.jp-tl, .fe-tip a.jp-tl { font-weight: 700; box-shadow: inset 0 -2px #f0b23e; border-radius: 0; display: inline; } .fe-tip a.jp-tl { color: #fff; }
.fe-tip a.jp-tl:hover, .fe-tip a.jp-tl:focus-visible { background: rgba(255,255,255,.2); box-shadow: inset 0 -2px #f0b23e; }
.jp-m-g { border-left-color: var(--good); } .jp-m-p { border-left-color: var(--bad); }
.jp-mf { font: 700 11px var(--display); letter-spacing: .06em; text-transform: uppercase; color: var(--muted); }
.jp-mr { display: flex; align-items: center; gap: 9px; min-width: 0; } .jp-mr b { font: 700 16px var(--display); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.jp-ms { font: 400 30px/1 "Anton", var(--display); } .jp-mm { font-size: 12.5px; color: var(--muted); } .jp-mi { min-height: 18px; font-size: 13.5px; } .jp-mi em { font-style: normal; color: var(--muted); }
.jp-bar { display: block; height: 7px; border-radius: 4px; background: var(--line); overflow: hidden; } .jp-bar i { display: block; height: 100%; border-radius: 4px; background: var(--accent); }
/* «De dónde viene», formato «Recorrido» (boceto B, elegido el 10/12/2026) */
.jp-rcs { list-style: none; margin: 0; padding: 0; position: relative; }
.jp-rcs::before { content: ""; position: absolute; left: 77px; top: 8px; bottom: 8px; width: 3px; background: #dbe3eb; }
.jp-rc { display: grid; grid-template-columns: 62px minmax(0, 1fr); gap: 34px; padding: 7px 0; position: relative; }
.jp-rc::before { content: ""; position: absolute; left: 73px; top: 21px; width: 11px; height: 18px; background: #9fb2c4; transform: skewX(-14deg); }
.jp-rc-hoy::before { background: var(--ambar, #f0b23e); height: 24px; top: 25px; }
.jp-rc-y { text-align: right; padding-top: 8px; display: grid; align-content: start; }
.jp-rc-y b { font: 400 26px/1 "Anton", var(--display); color: #12263a; }
.jp-rc-y span { font: 700 12px var(--display); color: var(--muted); letter-spacing: .08em; text-transform: uppercase; margin-top: 3px; }
.jp-rc-c { display: flex; gap: 14px; align-items: flex-start; padding: 10px 14px 12px; background: #f4f7fa; min-width: 0; }
.jp-rc-hoy .jp-rc-c { background: radial-gradient(120% 180% at 100% 0, #1d4468 0%, #12263a 60%); color: #fff; border-bottom: 4px solid var(--ambar, #f0b23e); padding: 14px 16px; }
.jp-rc-ces .jp-rc-c { margin-left: 26px; background: #fff; box-shadow: inset 3px 0 0 #23425f, 0 0 0 1px #e3e9ef; }
.jp-rc-fil .jp-rc-c, .jp-rc-can .jp-rc-c { background: #fff; box-shadow: 0 0 0 1px #e3e9ef; }
.jp-rc-c .crx { filter: none; margin-top: 2px; }
.jp-rc-t { flex: 1; min-width: 0; }
.jp-rc-n { margin: 0; text-align: left !important; } .jp-rc-n b { font: 700 16px var(--body, Roboto, sans-serif); }
.jp-rc-hoy .jp-rc-n b { font: 400 26px/1.1 "Anton", var(--display); text-transform: uppercase; letter-spacing: .02em; }
.jp-rc-s { margin: 2px 0 0; color: var(--muted); font-size: 13px; text-align: left !important; } .jp-rc-hoy .jp-rc-s { color: #b3c1d0; }
.jp-rc-k { margin: 6px 0; display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 13px; color: var(--muted); text-align: left !important; }
.jp-rc-k b { font: 400 20px "Anton", var(--display); color: #12263a; margin-right: 3px; }
.jp-rc-hoy .jp-rc-k { color: #b3c1d0; } .jp-rc-hoy .jp-rc-k b { color: #fff; font-size: 26px; }
.jp-rc-bar { display: block; height: 6px; background: #e3e9ef; position: relative; overflow: hidden; }
.jp-rc-bar::after { content: ""; position: absolute; inset: 0 auto 0 0; width: calc(var(--w) * 100%); background: #1b3550; }
.jp-rc-hoy .jp-rc-bar { background: rgba(255,255,255,.14); } .jp-rc-hoy .jp-rc-bar::after { background: var(--ambar, #f0b23e); }
.jp-tag { font: 700 10.5px var(--display); letter-spacing: .1em; text-transform: uppercase; font-style: normal; padding: 2px 7px; margin-left: 8px;
  vertical-align: 2px; background: #eef2f6; color: #4a5866; white-space: nowrap; }
.jp-tag-hoy { background: var(--ambar, #f0b23e); color: #12263a; } .jp-tag-ces { background: #fff; color: #12263a; box-shadow: inset 0 0 0 1.5px #23425f; }
.jp-bdg { flex: none; width: var(--s); height: calc(var(--s) * 1.1); display: inline-grid; place-items: center; padding-top: calc(var(--s) * .08); box-sizing: border-box;
  background: linear-gradient(var(--ambar, #f0b23e) 0 13%, #1b3550 13%); clip-path: polygon(50% 0, 100% 10%, 100% 60%, 50% 100%, 0 60%, 0 10%); }
.jp-bdg b { font: 400 calc(var(--s) * .32)/1 "Anton", var(--display); color: #fff; letter-spacing: .03em; }
@media (prefers-reduced-motion: no-preference) { .jp-rc-bar::after { animation: jp-crece .8s .15s cubic-bezier(.2,.7,.2,1) backwards; transform-origin: left; }
  .jp-esc li { animation: jp-sube .5s cubic-bezier(.2,.7,.2,1) backwards; animation-delay: calc(var(--h) * 70ms); transform-origin: bottom; }
  @keyframes jp-crece { from { transform: scaleX(0); } } @keyframes jp-sube { from { transform: scaleY(.2); opacity: 0; } } }
@media (max-width: 760px) {
  .jp-rcs::before { left: 51px; } .jp-rc { grid-template-columns: 40px minmax(0, 1fr); gap: 22px; } .jp-rc::before { left: 47px; }
  .jp-rc-y b { font-size: 19px; } .jp-rc-y span { font-size: 10.5px; }
  .jp-rc-c { padding: 9px 10px; gap: 10px; } .jp-rc-ces .jp-rc-c { margin-left: 12px; } .jp-rc-hoy .jp-rc-n b { font-size: 21px; } }
.jp-ss { list-style: none; margin: 0 0 8px; padding: 0; display: grid; }
/* columnas fijas: todas las filas iguales, sin que el contenido de una mueva las demás */
.jp-s { display: grid; grid-template-columns: 64px minmax(0, 1.25fr) 70px minmax(48px, 1fr) 390px; gap: 6px 12px; align-items: center; padding: 10px 0; border-bottom: 1px solid var(--line); font-size: 14px; }
.jp-ss-gk .jp-s { grid-template-columns: 64px minmax(0, 1.25fr) 70px minmax(48px, 1fr) 503px; }
.jp-st { font: 700 14px var(--display); color: var(--muted); } .jp-s .jp-tl { font: 700 15px var(--display); min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .jp-lg { font-size: 12.5px; color: var(--muted); }
.jp-nums { display: grid; grid-template-columns: 42px 120px 62px 64px 64px; gap: 4px 9px; font-size: 13px; color: var(--muted); white-space: nowrap; } .jp-nums b { color: var(--fg); font: 700 14.5px var(--display); }
.jp-ss-gk .jp-nums { grid-template-columns: 42px 120px 84px 94px 66px 50px; }
@media (max-width: 760px) { .jp-h { grid-template-columns: 1fr; justify-items: start; padding: 20px 18px; gap: 14px; } .jp-ph { width: 104px; height: 104px; } .jp-ring { width: auto; grid-template-columns: auto 1fr; align-items: center; text-align: left; gap: 12px; }
  .jp-ring svg { width: 84px; height: 84px; } .jp-ring b { top: 28px; left: 0; right: auto; width: 84px; text-align: center; font-size: 25px; } .jp-kp { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; } .jp-kp7 { grid-template-columns: repeat(2, minmax(0, 1fr)); } .jp-kp7 .jp-k1:last-child { grid-column: 1 / -1; } .jp-kp7 .jp-k1 b { font-size: 24px; white-space: nowrap; } .jp-k1 { padding: 10px; }
  .jp-ms-g { grid-template-columns: 1fr 1fr; gap: 8px; } .jp-m { padding: 10px; } .jp-ms { font-size: 24px; }
  .jp-s, .jp-ss-gk .jp-s { grid-template-columns: 62px minmax(0, 1fr) 64px; } .jp-s .jp-bar, .jp-s .jp-nums { grid-column: 1 / -1; }
  .jp-nums { grid-template-columns: 40px 118px repeat(3, minmax(0, 1fr)); gap: 4px 8px; } .jp-ss-gk .jp-nums { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
@media (prefers-reduced-motion: reduce) { .jp-r1 { animation: none; } }
/* aviso de baja junto al nombre (C24, 20/12/2026): el icono de las listas (cruz roja si está lesionado o de baja, círculo granate con S si está sancionado) y una etiqueta corta */
.jp-est { display: inline-flex; align-items: center; gap: 8px; margin: 10px 0 0; padding: 5px 12px 5px 8px; border-radius: 2px; background: #fff; color: #12263a; font: 700 12.5px/1.25 var(--display); letter-spacing: .04em; text-transform: uppercase; }
.jp-ic { flex: none; display: inline-grid; place-items: center; background: #c0392b; }
.jp-est-les .jp-ic { width: 18px; height: 18px; border-radius: 50%; } .jp-est-les .jp-ic::before { content: "+"; color: #fff; font: 700 16px/1 var(--display); margin-top: -1px; }
.jp-est .est-c { display: none; }
.jp-mot { margin: 8px 0 0; max-width: 62ch; color: #e3e9ef; font: 500 13.5px/1.45 var(--body); text-align: justify; hyphens: auto; }
.jp-fch { margin: 10px 0 0; padding-left: 10px; border-left: 3px solid #f0b23e; color: #fff; font: 700 13px/1.35 var(--display); letter-spacing: .03em; }
.jp-est-san .jp-ic { width: 18px; height: 18px; border-radius: 50%; background: #7d2318; } .jp-est-san .jp-ic::before { content: "S"; color: #fff; font: 700 13px/1 var(--display); }
/* en la ficha de jugador y en la de equipo, las líneas de resumen de los plegables van justificadas (20/12/2026) */
#jugador-ver .pl-res, .detail.team .pl-res { text-align: justify; }
#jugador-ver .pl-res .pl { font-weight: 700; }
/* «Con la selección»: la escalera de las inferiores, plegada con el botón de siempre (en claro, que va sobre el azul marino) */
.jp-sx details.pl-dd > summary { background: rgba(255,255,255,.14) !important; margin-top: 0; } .jp-sx details.pl-dd > summary:hover { background: rgba(255,255,255,.24) !important; }
.jp-sx details.pl-dd { border-top: 0; padding-top: 0; } .jp-sx details.pl-dd > summary + * { margin-top: 12px; }
/* móvil (C26, 20/12/2026): la cabecera ocupaba el 70 % de la primera pantalla; la foto o el escudo, pequeños junto al nombre, las etiquetas en una fila y el anillo de minutos al pie, en una línea */
@media (max-width: 760px) {
  .jp-h { grid-template-columns: 64px minmax(0, 1fr); grid-template-areas: "ph id" "ring ring"; gap: 8px 14px; padding: 14px 16px 12px; align-items: start; justify-items: stretch; }
  .jp-h > .jp-ph { grid-area: ph; width: 64px; height: 64px; box-shadow: 0 0 0 3px var(--c), 0 0 0 5px rgba(255,255,255,.12); } .jp-ph .cr { --s: 44px !important; }
  .jp-h > .jp-id { grid-area: id; min-width: 0; } .jp-h > .jp-ring { grid-area: ring; }
  .jp-eq { margin: 0 0 3px; gap: 4px 10px; font-size: 11px; letter-spacing: .06em; }
  .jp-n { font-size: 32px; }
  .jp-ch { margin: 8px 0 0; gap: 6px; flex-wrap: wrap; } .jp-ch span { padding: 4px 8px; font-size: 11px; }
  .jp-est { margin-top: 8px; padding: 4px 10px 4px 7px; font-size: 11.5px; white-space: nowrap; max-width: 100%; } .jp-est .est-l { display: none; } .jp-est .est-c { display: inline; }
  @media (max-width: 380px) { .jp-est { font-size: 10.5px; } }
  .jp-nt { margin: 8px 0 0; padding: 3px 10px 3px 3px; } .jp-nt b { min-width: 36px; height: 28px; font-size: 17px; }
  .jp-ring { grid-template-columns: auto 1fr; gap: 10px; justify-items: start; align-items: center; text-align: left; } .jp-ring svg { width: 46px; height: 46px; } .jp-ring b { top: 14px; width: 46px; font-size: 15px; } .jp-ring b small { font-size: 9px; } .jp-ring span { font-size: 12px; text-align: left; justify-self: start; align-self: center; }
}
.jv-f { width: 72px; height: 72px; border-radius: 50% !important; border: 3px solid rgba(255,255,255,.85); object-fit: cover; flex: none; }
.kp1 { border: 1px solid var(--line); border-radius: 8px; padding: 10px 12px; background: var(--surface); display: grid; gap: 4px; }
.kp1 b { font: 700 22px var(--display); color: var(--navy); } .kp1 small { font-size: 11.5px; color: var(--muted); }
.tb { display: block; height: 8px; background: var(--surface-2); } .tb i { display: block; height: 100%; }
.tb .good { background: var(--good); } .tb .bad { background: var(--bad); } .tb .mid { background: #8a96a3; }
.tp-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px 32px; align-items: start; }
.tp-m .an-h { margin: 6px 0; } .tp-r { display: grid; grid-template-columns: minmax(120px, 1.3fr) 1fr 58px; gap: 2px 10px; align-items: center; padding: 4px 0; }
.tp-n { font-size: 13px; } .tp-r b { font: 700 14px var(--display); text-align: right; } .tp-r small { grid-column: 2 / -1; font-size: 11px; color: var(--muted); margin-top: -2px; }
.tl-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 14px 24px; align-items: start; }
.tm-t .rv { display: inline-flex; align-items: center; gap: 6px; color: var(--fg); text-decoration: none; }
.tm-t .rv:hover span { text-decoration: underline; } .tm-t tr:hover .rv { color: var(--navy); }
.plc { margin-top: 14px; border: 1px solid var(--line); background: var(--surface); }
.plc summary { cursor: pointer; padding: 10px 14px; font: 700 13px var(--display); text-transform: uppercase; letter-spacing: .04em; color: var(--navy); list-style: none; }
.plc summary::-webkit-details-marker { display: none; } .plc summary::after { content: " ↓"; } .plc[open] summary::after { content: " ↑"; }
.plc .tbl-wrap, .plc .note { margin: 0 14px 10px; }
.pl-t .plg td { font: 700 11.5px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--muted); background: #f3f6f9; }
.pl-t .pl-n a { display: inline-flex; align-items: center; gap: 8px; color: var(--fg); text-decoration: none; } .pl-t .pl-n a:hover { text-decoration: underline; }
.cara { width: 28px; height: 28px; border-radius: 50% !important; background: #e3e7ec center / cover no-repeat; flex: none; display: inline-block; }
.cara:empty:not([style]) { background: #e3e7ec url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 28 28'%3E%3Ccircle cx='14' cy='11' r='5' fill='%23b6c0cb'/%3E%3Cpath d='M4 26c1-6 5-9 10-9s9 3 10 9' fill='%23b6c0cb'/%3E%3C/svg%3E") center / cover; }
.eqtop { display: block; } .eqtop .an-h { margin: 0 0 6px; } .eqtop ol { margin: 0; padding: 0; list-style: none; counter-reset: q; }
.eqtop li { display: flex; gap: 8px; align-items: baseline; font-size: 13.5px; padding: 4px 0; border-bottom: 1px solid var(--line); counter-increment: q; }
.eqtop li::before { content: counter(q) "."; color: var(--muted); min-width: 18px; } .eqtop li span, .eqtop li a { flex: 1; } .eqtop li b { font-family: var(--display); }
.eqtop li a { color: var(--fg); text-decoration: none; } .eqtop li a:hover { color: var(--accent); text-decoration: underline; }
.tm-t td a { display: inline-flex; gap: 6px; align-items: center; } .tm-t i.fG, .tm-t i.fE, .tm-t i.fP { font-style: normal; }
.tm-cf { display: flex; justify-content: space-between; font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .04em; color: var(--muted); }
.jv-tl { list-style: none; margin: 0; padding: 0 0 0 14px; border-left: 3px solid var(--line); display: grid; gap: 10px; }
.jv-tl li { position: relative; display: grid; grid-template-columns: 150px minmax(0, 1fr); gap: 2px 14px; align-items: baseline; }
.jv-tl li::before { content: ""; position: absolute; left: -21px; top: 6px; width: 11px; height: 11px; border-radius: 50%; background: var(--accent); border: 2px solid var(--surface); }
.jv-a { font: 700 13px var(--display); color: var(--muted); } .jv-tl b { display: inline-flex; gap: 6px; align-items: center; font: 700 15px var(--display); }
.jv-tl small { grid-column: 2; font-size: 12.5px; color: var(--muted); }
/* «Con la selección»: bloque azul marino con la bandera y la escalera de las inferiores (boceto B, 10/12/2026) */
.jp-sx { background: radial-gradient(120% 180% at 100% 0, #1d4468 0%, #12263a 60%); color: #fff; padding: 20px 22px 18px; border-bottom: 4px solid var(--ambar, #f0b23e);
  display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 12px 24px; align-items: center; }
.jp-sx-h { display: flex; align-items: center; gap: 14px; min-width: 0; }
.jp-sx-fl { --h: 40px; }
.jp-sx-h small { display: flex; align-items: center; gap: 8px; color: var(--ambar, #f0b23e); font: 700 11.5px/1.4 var(--display); letter-spacing: .14em; text-transform: uppercase; margin-bottom: 5px; }
.jp-sx-h small::before { content: ""; width: 8px; height: 15px; background: var(--ambar, #f0b23e); transform: skewX(-14deg); flex: none; align-self: flex-start; margin-top: 2px; }
.jp-sx-h b { display: block; padding-top: 3px; font: 400 34px/1.2 "Anton", var(--display); text-transform: uppercase; letter-spacing: .02em; }
.jp-sx-h span { color: #b3c1d0; font-size: 13.5px; }
.jp-sx-k { display: flex; gap: 26px; }
.jp-sx-k div { display: grid; justify-items: center; }
.jp-sx-k b { font: 400 54px/1 "Anton", var(--display); }
.jp-sx-k span { font: 700 11.5px var(--display); letter-spacing: .14em; text-transform: uppercase; color: var(--ambar, #f0b23e); }
.jp-sx-t { grid-column: 1 / -1; margin: 0; color: #c9d6e2; font-size: 13.5px; }
.jp-sx-i { grid-column: 1 / -1; border-top: 1px solid rgba(255,255,255,.14); padding-top: 12px; }
.jp-sx-i > p { margin: 0 0 10px; font: 700 12px var(--display); letter-spacing: .12em; text-transform: uppercase; color: #b3c1d0; }
.jp-esc { list-style: none; margin: 0; padding: 0; display: flex; align-items: flex-end; gap: 6px; }
.jp-esc li { flex: 1 1 0; min-width: 0; height: calc(46px + var(--h) * 14px); background: rgba(255,255,255,.1); padding: 8px; box-sizing: border-box;
  display: flex; flex-direction: column; justify-content: flex-end; }
.jp-esc li b { font: 400 16px "Anton", var(--display); text-transform: uppercase; letter-spacing: .03em; color: #fff; }
.jp-esc li span { font-size: 11.5px; color: #c9d6e2; overflow-wrap: anywhere; }
.jp-esc li.jp-esc-a { background: var(--ambar, #f0b23e); color: #12263a; } .jp-esc li.jp-esc-a span, .jp-esc li.jp-esc-a b { color: #12263a; }
.jp-sx-o { grid-column: 1 / -1; color: #c9d6e2; margin: 0; font-size: 13.5px; }
@media (max-width: 760px) {
  .jp-sx { grid-template-columns: minmax(0, 1fr); padding: 16px; } .jp-sx-k { justify-content: flex-start; } .jp-sx-k b { font-size: 44px; }
  .jp-sx-h b { font-size: 28px; } .jp-sx-fl { --h: 32px; }
  .jp-esc { flex-wrap: wrap; align-items: stretch; } .jp-esc li { flex: 1 1 calc(50% - 6px); height: auto; min-height: 50px; } }
.jv-w { display: inline-block; margin-top: 6px; color: var(--sky); font-size: 13px; }
@media (max-width: 760px) { .jv-tl li { grid-template-columns: 1fr; } .jv-tl small { grid-column: 1; } .tm-h { flex-direction: column; align-items: flex-start; } .tm-nx { width: 100%; box-sizing: border-box; min-width: 0; }
  .tm-v span { display: none; } .rs { min-width: 0; padding: 2px 5px; font-size: 10.5px; } .rs-m { min-width: 30px; margin-left: 4px; font-size: 14px; }
  .tm-p th:nth-child(2), .tm-p td:nth-child(2) { display: none; } .tm-t td, .tm-t th { padding-left: 6px; padding-right: 6px; }
  .w-l { display: none; } .w-s { display: inline; } .tm-js td, .tm-js th, .tm-ju td, .tm-ju th { padding: 7px 4px; font-size: 13px; } .tm-js th, .tm-ju th { font-size: 9.5px; letter-spacing: 0; }
  .tm-ju td { white-space: normal; } .tm-ju td.tm-r { white-space: nowrap; }
  .tm-js th:nth-child(3), .tm-js td:nth-child(3), .tm-js th:nth-child(5), .tm-js td:nth-child(5), .tm-js th:nth-child(9), .tm-js td:nth-child(9) { display: none; } .pj-grid { grid-template-columns: 1fr; } .tp-grid { grid-template-columns: 1fr; } }
/* «El jugador en 30 segundos», formato «Ficha técnica» (boceto A, 19/12/2026): casillas con icono y cifra grande, y debajo la carrera con escudos */
.j30-g { display: flex; flex-wrap: wrap; gap: 10px; }
.j30-c { flex: 1 1 170px; min-width: 0; background: #f3f6fa; padding: 13px 14px 14px; display: grid; gap: 7px; align-content: start; box-shadow: inset 0 -3px 0 #f0b23e; }
.j30-c.j30-w { flex: 2 1 280px; }
.j30-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.j30-lab { font: 700 11px "Roboto Condensed", var(--display), sans-serif; text-transform: uppercase; letter-spacing: .12em; color: var(--muted); }
.j30-ic { width: 22px; height: 22px; flex: none; color: #12263a; }
.j30-big { display: flex; align-items: baseline; gap: 6px; flex-wrap: wrap; min-width: 0; }
.j30-num { font: 400 34px/1 "Anton", var(--display), sans-serif; color: #12263a; letter-spacing: .01em; font-variant-numeric: tabular-nums; }
.j30-num.j30-t { font-size: 26px; overflow-wrap: anywhere; }
.j30-u { font: 600 13px "Roboto Condensed", var(--display), sans-serif; text-transform: uppercase; letter-spacing: .08em; color: var(--muted); }
.j30-sm { font: 500 12.5px "Roboto Condensed", var(--display), sans-serif; color: var(--muted); text-align: left; }
.j30-sm .jp-tl { font-weight: 700; color: #12263a; }
.j30-tri { width: 100%; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; } .j30-tri div { display: grid; gap: 2px; }
.j30-pais { display: flex; align-items: center; gap: 10px; min-width: 0; } .j30-pais .bdr { --h: 26px; }
.j30-ante { margin-top: 16px; } .j30-ante > .j30-lab { display: block; margin-bottom: 9px; }
.j30-fila { display: flex; flex-wrap: wrap; gap: 8px 4px; align-items: flex-start; }
.j30-k { display: grid; justify-items: center; align-content: start; gap: 5px; width: 84px; text-align: center; }
.j30-k > span { font: 600 12px/1.15 "Roboto Condensed", var(--display), sans-serif; color: #14202b; overflow-wrap: anywhere; }
.j30-k .jp-tag { margin: 0; vertical-align: baseline; }
.j30-k small { font: 500 11px "Roboto Condensed", var(--display), sans-serif; color: var(--muted); }
.j30-ar { align-self: flex-start; margin: 10px -2px 0; color: #f0b23e; font: 400 18px "Anton", var(--display), sans-serif; }
@media (max-width: 560px) {
  .j30-g { gap: 8px; } .j30-c { flex: 1 1 calc(50% - 8px); padding: 11px 11px 12px; } .j30-c.j30-w { flex: 1 1 100%; } .j30-num { font-size: 30px; } .j30-num.j30-t { font-size: 22px; }
  .j30-ar { display: none; } .j30-fila { gap: 10px 0; } .j30-k { width: 33.33%; } }
/* «Sus partidos»: la tira de la temporada (9/12/2026) */
.tz-sum { display: flex; flex-wrap: wrap; gap: 8px 22px; align-items: baseline; margin-bottom: 14px; font-size: 13.5px; color: var(--muted); }
.tz-sum b { font: 400 26px/1 var(--titular, "Anton", sans-serif); color: var(--navy); margin-right: 4px; }
.tz-ley { margin-left: auto; display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.tz-ley i { width: 12px; height: 12px; display: inline-block; margin-left: 8px; }
.tz-ley .rG { background: #2e7d4f; } .tz-ley .rE { background: #5d6975; } .tz-ley .rP { background: #b3362b; } .tz-ley .pend { background: #fff; box-shadow: inset 0 0 0 1.5px #c4ced8; }
.tz-row { display: grid; grid-template-columns: repeat(var(--n, 19), minmax(0, 1fr)); gap: 5px; }
a.tz { display: grid; justify-items: center; align-content: start; gap: 4px; padding: 7px 2px 6px; background: #fff; box-shadow: inset 0 0 0 1.5px #d5dde5;
  color: var(--navy); text-decoration: none; min-width: 0; transition: transform .15s ease, box-shadow .15s ease; }
a.tz small { font: 700 10.5px var(--display); letter-spacing: .04em; color: var(--muted); }
a.tz b { font: 400 16px/1 var(--titular, "Anton", sans-serif); color: var(--navy); white-space: nowrap; }
a.tz em { display: block; line-height: 0; color: var(--muted); } a.tz em .ico { width: 11px; height: 11px; fill: currentColor; }
a.tz.rG { background: #2e7d4f; } a.tz.rE { background: #5d6975; } a.tz.rP { background: #b3362b; }
a.tz.rG, a.tz.rE, a.tz.rP { box-shadow: none; } a.tz.rG *, a.tz.rE *, a.tz.rP * { color: #fff; }
a.tz.pend b { font: 700 12px/16px var(--display); color: var(--fg); }
a.tz.nx { box-shadow: inset 0 0 0 3px #f0b23e; }
a.tz { position: relative; } a.tz .tz-adl { position: absolute; left: 50%; bottom: -7px; transform: translateX(-50%); font: 700 8.5px/1 var(--body); text-transform: uppercase; letter-spacing: .05em; color: #12263a !important; background: #f0b23e; padding: 2px 4px; white-space: nowrap; }
a.tz.adl { padding-bottom: 17px; } a.tz .tz-lc { display: none; }
a.tz .tz-adl { bottom: 3px; } a.tz .tz-adl span { color: #12263a; }
a.tz:hover { transform: translateY(-3px); box-shadow: 0 8px 16px -10px rgba(18,38,58,.6); } a.tz.nx:hover { box-shadow: inset 0 0 0 3px #f0b23e, 0 8px 16px -10px rgba(18,38,58,.6); }
@media (max-width: 960px) { .tz-row { grid-template-columns: repeat(10, minmax(0, 1fr)); } }
@media (max-width: 560px) { .tz-row { grid-template-columns: repeat(6, minmax(0, 1fr)); } .tz-ley { margin-left: 0; } a.tz .tz-ll { display: none; } a.tz .tz-lc { display: inline; } }   /* «Adelantado» no cabe en la casilla del móvil (20/12/2026) */
@media (prefers-reduced-motion: no-preference) { .tz-row.mv-on > a.tz { animation-name: tz-pop; animation-duration: .4s; animation-delay: calc(var(--i, 0) * 25ms); } }
@keyframes tz-pop { from { opacity: 0; transform: translateY(10px) scale(.8); } }
/* 21/12/2026 (P21, P22): subtítulos de los bloques que entran dentro de otro y la línea de bajas de «La plantilla» */
.axc .tm-sub { margin: 22px 0 8px; padding-top: 14px; border-top: 1px solid var(--line, #e3e8ee); }
.ax-hero .tm-sub:first-child { margin-top: 4px; }
.pl-bj { display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px 14px; margin: 0 0 14px; padding: 10px 14px; background: #fff; border-left: 4px solid #f0b23e;
  box-shadow: 0 1px 2px rgba(18,38,58,.08), 0 10px 24px -20px rgba(18,38,58,.45); font-size: 14px; line-height: 1.45; color: #14202b; }
.pl-bj-t { font: 700 11.5px var(--display); text-transform: uppercase; letter-spacing: .1em; color: #12263a; margin-right: 4px; }
.pl-bj ul { display: flex; flex-wrap: wrap; gap: 8px 22px; margin: 0; padding: 0; list-style: none; flex: 1; min-width: 0; }
.pl-bj li { display: inline-flex; flex-wrap: wrap; align-items: baseline; gap: 2px 8px; min-width: 0; }
.pl-bj li b { font-weight: 700; color: #12263a; } .pl-bj li > span { color: #5a6673; font-size: 13px; text-align: left; }
.pl-bj .bjv { display: inline-block; text-align: left; } .pl-bj .bjv small { display: inline; margin-right: 5px; }
.pl-bj-0 { font-size: 14px; color: #5a6673; }
@media (max-width: 760px) { .pl-bj { padding: 10px 12px; } .pl-bj ul { flex-direction: column; gap: 10px; } }
"""
