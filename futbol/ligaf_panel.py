"""Panel de Liga F con la estructura de Primera (aprobado por el usuario el 17/12/2026, «sí a todo»).

Pestañas Jornada, Temporada, Estadísticas y Equipos (sin Apuestas ni Interno), con la barra, la marca, «Sigue a tu equipo»,
el buscador y la píldora del móvil de Primera. Liga F va sin apuestas y sin recuentos nuestros.

- Jornada: cabecera con cifras y el selector de jornadas, «Partido de la jornada» con la foto del estadio del club que
  juega en casa (desde el 22/12/2026), el 1 X 2 en casillas y el último cara a cara; la lista «Suave fina» de cada jornada; a la derecha,
  la clasificación con flechas y zonas, el Pichichi, las asistencias y las rachas en cuadritos.
- Ficha del partido: cabecera «Estadio» sin foto, vídeo oficial (canal de Liga F en YouTube), la línea del partido, el
  partido en cifras, los onces y los cambios (jugados); cómo llegan, lo que esperamos, la forma, el cara a cara y la ida.
- Temporada: cómo puede acabar la liga (barras de puntos, con una simulación del resto de partidos), la liga jornada a jornada,
  la tabla en el tiempo, goles y forma, récords y puntos remontados.
- Estadísticas: jugadoras, porteras y equipos (de los resúmenes de ESPN de cada partido), con la carrera del pichichi, el
  muro, las rematadoras y el comparador.
- Equipos: una tarjeta por equipo y su ficha («Sus partidos», «El equipo en 30 segundos», la plantilla y «En casa y
  fuera»); ficha de cada jugadora (se monta al abrirla, desde los datos que lleva la página).

Para no copiar los bloques de Primera se llaman sus funciones (report.py, temporada_extra.py, fichas_extra.py) dentro de
`_como_ligaf()`, que mientras dura cambia los escudos, colores y nombres por los de Liga F y sirve los datos de ESPN de
Liga F donde esas funciones leen la base de Primera. Al salir lo deja todo como estaba.
"""
from __future__ import annotations

import contextlib
import hashlib
import html
import json
import math
import re

import numpy as np
import pandas as pd

from . import fila_abre
from . import config, crests, db, nombres
from . import columnas   # Jornada en ordenador: las dos columnas acaban a la par (23/12/2026)
from .tema import fm_i
from . import ligaf as LF
from . import web as _web   # modo web (LAB_WEB=1): dirección de «Compartir»

e = html.escape
TZ = "Europe/Madrid"
SEASON, PREV = "LF-2026-27", "LF-2025-26"     # con prefijo: el archivo de «Así fue cada jornada» de Primera no se cuela
INICIO = pd.Timestamp(LF.INICIO)
OUT = LF.OUT

# color de cada club (para el «Partido de la jornada», las barras y las tarjetas): el de la camiseta
COLOR = {"Barcelona": "#a50044", "Real Madrid": "#c9b26b", "Atlético Madrid": "#cb3524", "Athletic Club": "#ee2523",
         "Espanyol": "#1f5fa8", "Tenerife": "#1d3f8f", "Madrid CFF": "#7a1f2b", "Dux Logroño": "#8c1d3a",
         "Real Sociedad": "#0067b1", "FC Badalona": "#3a3a3a", "Deportivo": "#2a5caa", "Eibar": "#8c1d3a", "Sevilla": "#d8232a",
         "Alavés": "#1b4f9c", "Granada": "#c8102e", "Valencia": "#e87c1e", "Levante": "#003e7e", "Alhama": "#c8102e"}
CORTO = {"Barcelona": "Barça", "Atlético Madrid": "Atlético", "Athletic Club": "Athletic", "Deportivo": "Dépor",
         "FC Badalona": "Badalona", "Dux Logroño": "Logroño"}
OFICIAL = {"Barcelona": "FC Barcelona", "Atlético Madrid": "Atlético de Madrid", "Real Madrid": "Real Madrid",
           "Athletic Club": "Athletic Club", "Espanyol": "RCD Espanyol", "Tenerife": "Costa Adeje Tenerife", "Madrid CFF": "Madrid CFF",
           "Dux Logroño": "DUX Logroño", "Real Sociedad": "Real Sociedad", "FC Badalona": "FC Badalona Women",
           "Deportivo": "RC Deportivo", "Eibar": "SD Eibar", "Sevilla": "Sevilla FC", "Alavés": "Deportivo Alavés",
           "Granada": "Granada CF", "Valencia": "Valencia CF", "Levante": "Levante UD"}
FEM = {"Real Sociedad"}


# --------------------------------------------------------------------------------------------------- datos
def _local(s) -> pd.Series:
    return pd.to_datetime(s, utc=True).dt.tz_convert(TZ).dt.tz_localize(None)


def _jornadas(M: pd.DataFrame) -> pd.Series:
    """Número de jornada de cada partido: cada equipo juega una vez por jornada, así que, por orden de fecha, cada partido
    va a la primera jornada que ninguno de los dos ha jugado aún (un aplazado vuelve a la suya)."""
    usadas: dict = {}
    out = {}
    for x in M.sort_values(["date", "match_id"]).itertuples():
        a, b = usadas.setdefault(x.home, set()), usadas.setdefault(x.away, set())
        j = 1
        while j in a or j in b:
            j += 1
        a.add(j); b.add(j)
        out[x.Index] = j
    return pd.Series(out)


def cargar() -> tuple[pd.DataFrame, dict]:
    """Los partidos de Liga F con las columnas de la base de Primera (fthg, ftag, matchday, season, cifras de equipo) y los
    resúmenes de ESPN de cada partido jugado de la temporada."""
    df = pd.read_json(LF.DIR / "partidos.json", orient="records")
    R = _resumenes()
    M = pd.DataFrame({"match_id": df.id.astype(str), "ko": pd.to_datetime(df.date, utc=True), "home": df.home, "away": df.away,
                      "fthg": pd.to_numeric(df.hg, errors="coerce"), "ftag": pd.to_numeric(df.ag, errors="coerce"),
                      "played": df.played.astype(bool)})
    M["date"] = _local(M.ko)
    M["time"] = M.date.dt.strftime("%H:%M")
    M["season"] = np.where(M.date >= INICIO, SEASON, PREV)
    M.loc[~M.played, ["fthg", "ftag"]] = np.nan
    M["matchday"] = np.nan
    for s in (SEASON, PREV):
        k = M.season == s
        M.loc[k, "matchday"] = _jornadas(M[k])
    num = lambda v: pd.to_numeric(v, errors="coerce")
    cols = {"hs": ("h", "totalShots"), "as_": ("a", "totalShots"), "hst": ("h", "shotsOnTarget"), "ast": ("a", "shotsOnTarget"),
            "hc": ("h", "wonCorners"), "ac": ("a", "wonCorners"), "hy": ("h", "yellowCards"), "ay": ("a", "yellowCards"),
            "hr": ("h", "redCards"), "ar": ("a", "redCards"), "hf": ("h", "foulsCommitted"), "af": ("a", "foulsCommitted"),
            "hposs": ("h", "possessionPct"), "hsv": ("h", "saves"), "asv": ("a", "saves")}
    for c, (s, k) in cols.items():
        M[c] = [num(((R.get(i) or {}).get("est") or {}).get(s, {}).get(k)) for i in M.match_id]
    M["hxg"] = M["axg"] = np.nan
    hh, ha = [], []
    for i in M.match_id:
        g = (R.get(i) or {}).get("goles") if (R.get(i) or {}).get("ok") else None
        hh.append(sum(1 for x in g if x["s"] == "h" and x["min"] <= 45) if g is not None else np.nan)
        ha.append(sum(1 for x in g if x["s"] == "a" and x["min"] <= 45) if g is not None else np.nan)
    M["hthg"], M["htag"] = hh, ha
    # 17/12/2026: ESPN pone a toda una jornada sin fijar el mismo día y la misma hora (domingo a las 21:00): con cuatro o
    # más partidos por jugar a la misma hora, día y hora están por confirmar (como las jornadas sin hora de Primera).
    M["pc"] = por_confirmar(M)
    return M.sort_values("date").reset_index(drop=True), R


def _resumenes() -> dict:
    """Los resúmenes de ESPN con las tarjetas del acta (jugada a jugada) en las cifras de equipo: la estadística de equipo de
    ESPN no siempre cuadra con ella y en la web cada cifra sale de una sola fuente (25/12/2026). La segunda amarilla cuenta
    como roja, igual que en Primera. Un partido sin acta completa se queda con la estadística de equipo. No se guarda."""
    R = LF.resumenes()
    for x in R.values():
        est = x.get("est") or {}
        if not x.get("ok") or "tarj" not in x:
            continue
        for s in ("h", "a"):
            if est.get(s):
                est[s]["yellowCards"] = sum(1 for t in x["tarj"] if t["s"] == s and t["t"] == "y")
                est[s]["redCards"] = sum(1 for t in x["tarj"] if t["s"] == s and t["t"] == "r")
    return R


def por_confirmar(M: pd.DataFrame) -> pd.Series:
    """True en los partidos por jugar cuyo día y hora están por confirmar: cuatro o más a la misma hora el mismo día
    (misma regla en el panel de Liga F y en la Portada). `M` lleva `date` (con o sin zona) y `played`."""
    hora = M.date.dt.strftime("%H:%M")
    out = pd.Series(False, index=M.index)
    k = ~M.played.astype(bool)
    if k.any():
        n = M[k].groupby([M.date[k].dt.date, hora[k]]).date.transform("size")
        out.loc[n.index] = n >= 4
    return out


def player_stats(M: pd.DataFrame, R: dict) -> pd.DataFrame:
    """Una fila por jugadora y partido, con las columnas de player_stats de Primera."""
    lado = dict(zip(M.match_id, zip(M.home, M.away)))
    rows = []
    for mid, x in R.items():
        if mid not in lado:
            continue
        for j in x.get("jug") or []:
            rows.append({"match_id": mid, "player_id": j["pid"], "player": j["j"], "team": lado[mid][0 if j["s"] == "h" else 1],
                         "side": "home" if j["s"] == "h" else "away", "pos": "G" if j["pos"] == "G" else j["pos"], "starter": int(j["tit"]),
                         "minutes": j["min"], "totalGoals": j["g"], "goalAssists": j["a"], "totalShots": j["sh"], "shotsOnTarget": j["sot"],
                         "yellowCards": j["y"], "redCards": j["r"], "foulsCommitted": 0, "foulsSuffered": 0, "offsides": 0,
                         "saves": j["sv"] if j["pos"] == "G" else np.nan, "goalsConceded": j["gc"], "ownGoals": j["pp"]})
    cols = ["match_id", "player_id", "player", "team", "side", "pos", "starter", "minutes", "totalGoals", "goalAssists", "totalShots",
            "shotsOnTarget", "yellowCards", "redCards", "foulsCommitted", "foulsSuffered", "offsides", "saves", "goalsConceded", "ownGoals"]
    return pd.DataFrame(rows, columns=cols)


def _posicion(pos_list) -> str:
    """Línea de una jugadora por la posición más repetida en sus partidos (sin contar «SUB»)."""
    from collections import Counter
    c = Counter(p for p in pos_list if p and p != "SUB")
    p = c.most_common(1)[0][0] if c else ""
    if p == "G":
        return "POR"
    if re.match(r"^(CD|LB|RB|LWB|RWB|SW|D)\b", p):
        return "DEF"
    if re.match(r"^(CF|ST|F|LW|RW|LF|RF)\b", p):
        return "DEL"
    return "MED" if p else ""


def simular(M: pd.DataFrame, n: int = 5000, seed: int = 7) -> pd.DataFrame:
    """Cómo puede acabar la liga: los partidos que quedan, con los goles esperados del modelo de Liga F (ligaf.model)."""
    cur = M[M.season == SEASON]
    jug, quedan = cur[cur.played], cur[~cur.played]
    eqs = sorted(set(cur.home) | set(cur.away))
    if jug.empty:
        return pd.DataFrame()
    base = {t: [0, 0, 0] for t in eqs}
    for r in jug.itertuples():
        for t, a, b in ((r.home, r.fthg, r.ftag), (r.away, r.ftag, r.fthg)):
            base[t][0] += 3 if a > b else (1 if a == b else 0); base[t][1] += int(a - b); base[t][2] += int(a)
    df = pd.DataFrame({"date": pd.to_datetime(M.ko), "home": M.home, "away": M.away, "hg": M.fthg, "ag": M.ftag, "played": M.played})
    Mo = LF.model(df, pd.Timestamp.now(tz="UTC"))
    idx = {t: i for i, t in enumerate(eqs)}
    rng = np.random.default_rng(seed)
    P = np.tile(np.array([base[t][0] for t in eqs], float), (n, 1))
    D = np.tile(np.array([base[t][1] for t in eqs], float), (n, 1))
    G = np.tile(np.array([base[t][2] for t in eqs], float), (n, 1))
    for r in quedan.itertuples():
        _, _, _, lh, la = LF.probs(Mo, r.home, r.away)
        gh, ga = rng.poisson(lh, n), rng.poisson(la, n)
        i, j = idx[r.home], idx[r.away]
        P[:, i] += np.where(gh > ga, 3, np.where(gh == ga, 1, 0)); P[:, j] += np.where(ga > gh, 3, np.where(gh == ga, 1, 0))
        D[:, i] += gh - ga; D[:, j] += ga - gh; G[:, i] += gh; G[:, j] += ga
    clave = P * 1e6 + D * 1e3 + G + rng.random(P.shape) * 1e-3
    puesto = (-clave).argsort(axis=1).argsort(axis=1) + 1
    k = len(eqs)
    return pd.DataFrame({"equipo": eqs, "puntos_actuales": [base[t][0] for t in eqs], "puntos_esperados": P.mean(axis=0),
                         "campeon": (puesto == 1).mean(axis=0), "zona1": (puesto <= 3).mean(axis=0),
                         "descenso": (puesto >= k - 1).mean(axis=0)})


# --------------------------------------------------------------------------------------------------- escudos y nombres
_LFCR: dict = {}


def _img(team: str, size: int = 24, cls: str = "cr") -> str:
    src = _LFCR.get(team)
    if not src:
        return _ORIG["img"](team, size, cls)
    cid = hashlib.md5(team.encode()).hexdigest()[:8]
    crests._USED[cid] = src
    return f'<i class="{cls} crx crx-{cid}" data-t="{crests.tslug(team)}" style="--s:{size}px" aria-hidden="true"></i>'


def _color(team: str, default: str = "#1b3550") -> str:
    return COLOR.get(team, default)


def _corto(t: str) -> str:
    return CORTO.get(t, t)


def _oficial(t: str) -> str:
    return OFICIAL.get(t, t)


def _el(t: str, mayus: bool = False) -> str:
    a = "la" if t in FEM else "el"
    return f"{a.capitalize() if mayus else a} {_corto(t)}"


def _del(t: str) -> str:
    return f"de la {_corto(t)}" if t in FEM else f"del {_corto(t)}"


def _al(t: str) -> str:
    return f"a la {_corto(t)}" if t in FEM else f"al {_corto(t)}"


_ORIG: dict = {}
PIDS: dict = {}       # nombre de la jugadora → su id de ESPN (para enlazar los nombres a su ficha)


def _jl(name, team: str | None = None) -> str:
    pid = PIDS.get(str(name))
    return f"<a class='pl' href='#j/{e(pid)}'>{e(str(name))}</a>" if pid else e(str(name))


def _goles_tx(orig):
    """El orden de los goles de temporada_extra contando también los 0-0 (sin goles no hay minuto que falte): sin ellos
    las remontadas decían «del resto no tenemos el minuto» por los partidos sin goles."""
    def f(p):
        out = orig(p)
        for r in p.itertuples():
            if r.fthg == 0 and r.ftag == 0 and r.match_id not in out:
                out[r.match_id] = {"lados": [], "min": []}
        return out
    return f


@contextlib.contextmanager
def _como_ligaf(M: pd.DataFrame, ps: pd.DataFrame, goles: pd.DataFrame, sids: dict):
    """Mientras dura, las funciones de Primera (report, temporada_extra, fichas_extra) pintan Liga F: escudos, colores y
    nombres de Liga F, zonas de su tabla (Champions las tres primeras, descenso las dos últimas) y los datos de ESPN donde
    leen la base de Primera. Al salir se deja todo como estaba."""
    from . import report as R
    from . import temporada_extra as TX

    def query(sql, params=()):
        if "player_stats" in sql:
            return ps.copy()
        if "pbp_goals" in sql:
            return goles.copy()
        raise LookupError("sin esa tabla en Liga F")

    def load_table(name):
        return ps.copy() if name == "player_stats" else None

    cambios = [(crests, "img", _img), (crests, "color", _color), (crests, "kit", lambda t: (_color(t), "#ffffff", "liso")),
               (nombres, "corto", _corto), (nombres, "oficial", _oficial), (nombres, "el", _el), (nombres, "del_", _del),
               (nombres, "al", _al), (config, "ZONAS_TABLA", (3, 0, 2)), (config, "ZONA_CONF", 0), (config, "SEGUNDA", False), (db, "query", query),
               (db, "load_table", load_table), (TX, "_sids", lambda: dict(sids)), (R, "jl", _jl), (TX, "_goles", _goles_tx(TX._goles)),
               (TX, "trofeos_html", lambda *a, **k: "")]   # el Zamora y el Zarra son de las ligas de hombres
    viejo = [(m, k, getattr(m, k)) for m, k, _ in cambios]
    _ORIG["img"] = crests.img
    ref = R.MATCHES_REF.get("m")
    try:
        for m, k, v in cambios:
            setattr(m, k, v)
        R.MATCHES_REF["m"] = M
        yield R
    finally:
        for m, k, v in viejo:
            setattr(m, k, v)
        if ref is None:
            R.MATCHES_REF.pop("m", None)
        else:
            R.MATCHES_REF["m"] = ref


# --------------------------------------------------------------------------------------------------- piezas
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def _sid(mid) -> str:
    return f"f-{mid}"


def _tabla(M: pd.DataFrame, before=None) -> dict:
    """{equipo: (puesto, puntos, pj, gf, gc)} de la temporada en curso con lo jugado antes de una fecha."""
    p = M[(M.season == SEASON) & M.played]
    if before is not None:
        p = p[p.date < before]
    st = {t: [0, 0, 0, 0, 0] for t in set(M[M.season == SEASON].home) | set(M[M.season == SEASON].away)}
    for r in p.itertuples():
        for t, a, b in ((r.home, r.fthg, r.ftag), (r.away, r.ftag, r.fthg)):
            s = st[t]
            s[0] += 3 if a > b else (1 if a == b else 0); s[1] += 1; s[2] += int(a); s[3] += int(b)
    orden = sorted(st, key=lambda t: (-st[t][0], -(st[t][2] - st[t][3]), -st[t][2], t))
    return {t: (i + 1, st[t][0], st[t][1], st[t][2], st[t][3]) for i, t in enumerate(orden)}


def _res(x, t) -> tuple[int, int, str]:
    gf, ga = (x.fthg, x.ftag) if x.home == t else (x.ftag, x.fthg)
    return int(gf), int(ga), ("G" if gf > ga else ("E" if gf == ga else "P"))


def _chips(M, t, before, side="h", n=5) -> str:
    """La racha en cuadritos con su letra, con el último partido junto al escudo y resaltado; al pulsar, el globo."""
    g = M[M.played & ((M.home == t) | (M.away == t)) & (M.date < before)].tail(n)
    out = []
    for i, x in enumerate(g.itertuples()):
        gf, ga, k = _res(x, t)
        casa = x.home == t     # 18/12/2026: letra V/E/D y globo con los cinco partidos, como en Primera
        from .tema import cid_de as _cd
        out.append(fm_i(k, i == len(g) - 1, len(g) - 1 - i, _corto(x.away if casa else x.home), gf, ga, casa, f"{x.date:%d/%m}", _sid(x.match_id),
                        _cd(_img(x.away if casa else x.home, 20))))
    return "<span class='fm'>" + "".join(out[::-1] if side == "a" else out) + "</span>"


def _p3(M, x):
    """1 X 2, goles esperados y la matriz de marcadores con lo jugado antes del partido."""
    df = pd.DataFrame({"date": M.ko, "home": M.home, "away": M.away, "hg": M.fthg, "ag": M.ftag, "played": M.played})
    Mo = LF.model(df, x.ko)
    if not Mo:
        return None
    return LF.probs(Mo, x.home, x.away)


def _dia(d: pd.Timestamp) -> str:
    dias = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
    return f"{dias[d.weekday()]} {d.day} de {MESES[d.month - 1]}"


def _cuando(x, hora: bool = True) -> str:
    """El día (y la hora) de un partido; si están por confirmar, la semana de la jornada."""
    if getattr(x, "pc", False):
        return f"Jornada del {x.date.day} de {MESES[x.date.month - 1]} · día y hora por confirmar"
    return _dia(x.date) + (f" · {x.date:%H:%M}" if hora and not x.played else "")


# Fotos de Liga F (22 y 23/12/2026, pedido suyo: «hay que poner alguna imagen como en Primera y Segunda»; el 23/12, también en
# la ficha del partido, el vídeo, la cabecera de equipo y Equipos): la del estadio del club, siempre interior y con césped.
# Con nombre, juega ahí de verdad y en «Partido de la jornada» se dice el campo; con `False` juega en su ciudad deportiva y
# el nombre no sale, para no dar por hecho dónde se juega. Como en Primera, cada sitio puede llevar otra foto del mismo campo:
# 2 = Partido de la jornada (la de esta tabla); 1 = ficha del partido y tarjeta de Equipos; 3 = cabecera de equipo
# (`usos` de encuadres.json, con el nombre del club en ese catálogo).
FOTO_CAMPO = {
    "Athletic Club": ("athletic-club--3.jpg", False), "Barcelona": ("barcelona--2.jpg", False),
    "Real Madrid": ("real-madrid.jpg", False), "Atlético Madrid": ("atletico-de-madrid.jpg", False),
    "Espanyol": ("espanyol.jpg", False), "Sevilla": ("sevilla.jpg", False), "Valencia": ("valencia.jpg", False),
    "Granada": ("granada.jpg", False), "Alavés": ("alaves--3.jpg", "Mendizorroza"), "Deportivo": ("deportivo--2.jpg", "Riazor"),
    "Eibar": ("eibar--2.jpg", "Ipurua"), "Tenerife": ("tenerife.jpg", "Heliodoro Rodríguez López"),
    "Real Sociedad": ("real-sociedad-b--2.jpg", "Zubieta"),
}
FOTO_CLUB = {"Atlético Madrid": "Atlético de Madrid", "Real Sociedad": "Real Sociedad B"}   # nombre en el catálogo de fotos
FOTO_SITIO = {("Deportivo", 1): "deportivo--2.jpg"}   # la 1 del catálogo es la grada con el campo invadido: aquí, césped
# Partidos jugados en un campo del que hay foto: la de ese campo, con su nombre encima. En los demás, la foto es la del club y
# dónde se jugó va escrito con la fecha («en Lezama»), para que no parezca el pie de la foto.
CAMPO_FOTO = {"San Mamés": "", "Spotify Camp Nou": "", "Riazor": "", "Ipurua": "", "Mendizorroza": "", "Zubieta": "",
              "Estadio Heliodoro Rodríguez López": "", "Reale Arena": "real-sociedad.jpg"}      # "" = la que ya le toca
CAMPO_NOMBRE = {"Alfredo Di Stéfano Stadium": "Estadio Alfredo Di Stéfano", "Mendizorrotza": "Mendizorroza",
                "Instalaciones de Zubieta": "Zubieta", "Instalaciones de Lezama Campo 2": "Lezama",
                "Dépor Training Center Campo Arsenio Iglesias": "Campo Arsenio Iglesias"}
# Quien no tiene foto lleva una neutra: césped y banderín, acercada para que no se lea ni se reconozca ningún campo.
# {equipo: (foto, encuadre)}; "" es la de cualquier otro.
FOTO_NEUTRA = {
    "": ("eldense.jpg", {"x": .22, "y": .72, "zoom": 1.28, "techo": .2}),
    "FC Badalona": ("valladolid.jpg", {"x": .41, "y": .8, "zoom": 1.75, "techo": .42}),
    "Madrid CFF": ("leganes--2.jpg", {"x": .3, "y": .72, "zoom": 1.35, "techo": .2}),
}


def _foto_campo(t: str, sitio: int = 2, escritorio: float = 2.4, movil: float = 1.1) -> tuple[str, str, str]:
    """(foto, encuadre en variables CSS, nombre del campo o «») del equipo `t` en ese sitio. Sin foto del club, la neutra."""
    from . import fotos
    fn, campo = FOTO_CAMPO.get(t, ("", False))
    if fn and sitio != 2:
        fn = FOTO_SITIO.get((t, sitio)) or fotos.variante(FOTO_CLUB.get(t, t), sitio)[0] or fn
    if fn and (fotos.DIR / fn).exists():
        return fn, fotos.estilo(fn, escritorio, movil), campo or ""
    fn, foco = FOTO_NEUTRA.get(t) or FOTO_NEUTRA[""]
    if (fotos.DIR / fn).exists():
        return fn, fotos.estilo(fn, escritorio, movil, foco), ""
    return "", "", ""


def _campo_nombre(est: str | None) -> str:
    return CAMPO_NOMBRE.get(est or "", est or "")


def hero_html(M, x, tab: dict) -> str:
    """«Partido de la jornada» en el bloque «Estadio» de Primera (18/12/2026, «Liga F como Primera»): los equipos apilados
    con su escudo y su nombre, el 1 X 2 en Anton sobre la barra (o el marcador) y, desde el 22/12/2026, la foto del estadio
    del club que juega en casa (`FOTO_CAMPO`), con el mismo encuadre y velo que en Primera. Debajo, la franja de Primera: cómo llega cada uno y el último enfrentamiento."""
    h, a = x.home, x.away
    when = _cuando(x)
    def eq(t):
        return f"<div class='ph-t'>{_img(t, 76)}<b>{e(_oficial(t))}</b></div>"
    if x.played:
        mid = f"<div class='hsc'>{int(x.fthg)}<i>-</i>{int(x.ftag)}</div>"
        when, strip = "Final · " + when, ""
    else:
        mid, strip = "<div class='hvs'>contra</div>", ""
        p = _p3(M, x)
        if p:
            q = LF.pct3(*p[:3])
            bar = "".join(f"<i class='{k}' style='flex:{v:.3f}'></i>" for k, v in zip(("h", "d", "a"), p[:3]))
            txt = "".join(f"<span class='{k}'><b>{q[i]} %</b><small>{e(t)}</small></span>"
                          for i, (k, t) in enumerate(zip(("h", "d", "a"), (_corto(h), "Empate", _corto(a)))))
            strip = f"<div class='ph-pr'><div class='ph-bar'>{bar}</div><div class='ph-pl'>{txt}</div></div>"
    fn, enc, campo = _foto_campo(h)
    # sin foto, el color oscurecido: con el dorado del Madrid o el naranja del Valencia el blanco no se leería
    bg = f"{enc}--ft:url(fotos/{fn})" if fn else (f"background:linear-gradient(118deg,color-mix(in srgb,{_color(h)} 55%,#0e1a26) 0%,#0e1a26 46%,#0e1a26 72%,"
          f"color-mix(in srgb,{_color(a)} 55%,#0e1a26) 128%)")
    hero = (f"<a class='ph-hero lnk noside lf-ph' href='#{_sid(x.match_id)}' aria-label='Ver la ficha de {e(h)} - {e(a)}'>"
            f"<div class='ph-img{' ft' if fn else ''}' style=\"{bg}\"><div class='ph-ov'><div class='ph-lab'><span>Partido de la jornada</span><span>{e(when)}</span></div>"
            f"{eq(h)}<div class='ph-mid'>{mid}</div>{eq(a)}{strip}</div>"
            f"{f'<span class=ph-st>{e(campo)}</span>' if campo else ''}</div></a>")
    # franja de debajo, como la de Primera (no hay bajas registradas en Liga F: va cómo llega cada una)
    def llega(t, side):
        return (f"<div><span class='st-pl-u'>{_chips(M, t, x.date, side)}</span>"
                f"<span class='st-pl-tx'><small>Cómo llega</small><b>{e(_corto(t))}</b></span></div>")
    prev = M[M.played & (M.date < x.date) & (((M.home == h) & (M.away == a)) | ((M.home == a) & (M.away == h)))].tail(1)
    if len(prev):
        y = prev.iloc[0]
        inner = (f"<span class='st-pl-u'>{_img(y.home, 24)}<span class='st-pl-s'>{int(y.fthg)}<i>-</i>{int(y.ftag)}</span>{_img(y.away, 24)}</span>"
                 f"<span class='st-pl-tx'><small>Último enfrentamiento</small><b>{MESES[y.date.month - 1].capitalize()} de {y.date.year}"
                 f"{' →' if y.season == SEASON else ''}</b></span>")
        cara = f"<a href='#{_sid(y.match_id)}'>{inner}</a>" if y.season == SEASON else f"<div>{inner}</div>"
    else:
        cara = "<div><span class='st-pl-tx'><small>Último enfrentamiento</small><b>Primera vez en Liga F</b></span></div>"
    pie = (f"<div class='st-pl lf-pl'><div class='st-pl-r' style='grid-template-columns:minmax(0,1fr) minmax(0,1fr) minmax(0,1fr)'>"
           f"{llega(h, 'h')}{cara}{llega(a, 'a')}</div></div>")
    return hero + pie


def _destacado(M, g: pd.DataFrame, tab: dict):
    """El partido de la jornada: el de los dos equipos mejor clasificados (entre los ocho primeros, si hay)."""
    if g.empty:
        return None
    k = lambda x: tab.get(x.home, (99,))[0] + tab.get(x.away, (99,))[0]
    xs = sorted(g.itertuples(), key=k)
    return xs[0]


APUESTA: dict = {}      # la apuesta de la jornada actual, para la Portada (data/ligaf/portada.json)


def _guarda_portada(pick: dict | None, extra: dict | None = None) -> None:
    """Lo que la Portada toma de Liga F y no sale de partidos.json: la apuesta de la jornada y, desde el 21/12/2026, la jornada en
    curso, las goleadoras, las cifras de la temporada y la última jornada cerrada (con su resultado más abultado)."""
    import json
    f = LF.DIR / "portada.json"
    txt = json.dumps({"pick": pick, **(extra or {})}, ensure_ascii=False, indent=1)
    try:
        if f.read_text(encoding="utf-8") == txt:
            return
    except OSError:
        pass
    f.write_text(txt, encoding="utf-8")


def portada_datos(M: pd.DataFrame, ps: pd.DataFrame, md_def: int) -> dict:
    """Los datos de Liga F que enseña la Portada con la liga elegida: jornada en curso y si su día y hora están por confirmar,
    goleadoras y asistentes, cifras de la temporada y la última jornada cerrada. No inventa nada: lo que falta, no sale."""
    from . import temporada_extra as TX
    cur = M[M.season == SEASON]
    jug = cur[cur.played]
    out: dict = {"md": int(md_def)}
    sig = cur[cur.matchday == md_def]
    out["pc"] = bool(len(sig) and (~sig.played).any() and sig[~sig.played].pc.all())
    if jug.empty:
        return out
    try:
        agg = nombres.un_nombre(ps[ps.match_id.isin(set(jug.match_id))]).sort_values("match_id").groupby("player_id").agg(
            player=("player", "last"), team=("team", "last"), goals=("totalGoals", "sum"), assists=("goalAssists", "sum"),
            mins=("minutes", "sum"), pj=("minutes", lambda v: int((v > 0).sum())))
        top = agg.sort_values(["goals", "assists", "mins", "player"], ascending=[False, False, True, True]).head(5)
        out["scorers"] = [{"player": r.player, "team": r.team, "goals": int(r.goals), "assists": int(r.assists), "pj": int(r.pj),
                           "mpg": int(round(r.mins / r.goals)) if r.goals else None, "pid": str(pid)} for pid, r in top.iterrows() if r.goals]
        ta = agg.sort_values(["assists", "goals", "mins", "player"], ascending=[False, False, True, True]).head(3)
        out["assisters"] = [{"player": r.player, "team": r.team, "assists": int(r.assists), "pid": str(pid)} for pid, r in ta.iterrows() if r.assists]
    except Exception as ex:
        print(f"[aviso] goleadoras para la Portada: {ex}")
    try:
        out["cifras"] = TX.cifras_temporada(cur)
    except Exception as ex:
        print(f"[aviso] cifras de la temporada para la Portada: {ex}")
    ult = int(jug.matchday.max())
    g = jug[jug.matchday == ult]
    todos = cur[cur.matchday == ult]
    if len(g) * 2 > len(todos):
        d = g.assign(_d=(g.fthg - g.ftag).abs(), _t=g.fthg + g.ftag).sort_values(["_d", "_t", "date"], ascending=[False, False, True]).iloc[0]
        out["jornada"] = {"md": ult, "stats": [int(len(g)), int((g.fthg + g.ftag).sum()), int((g.fthg > g.ftag).sum()),
                                               int((g.fthg == g.ftag).sum()), int((g.fthg < g.ftag).sum())],
                          "mayor": {"home": d.home, "away": d.away, "hg": int(d.fthg), "ag": int(d.ftag), "empate": bool(not d._d)}}
    return out


def paron_html(M) -> str:
    """El parón (21/12/2026): mientras la jornada siguiente no tenga ni día ni hora (ningún partido con hora fijada), una franja
    con los resultados de la última jornada jugada, en una fila que se desliza. Cuando la siguiente ya tiene hora, no sale."""
    cur = M[M.season == SEASON]
    jug = cur[cur.played]
    if jug.empty:
        return ""
    ult = int(jug.matchday.max())
    sig = cur[cur.matchday == ult + 1]
    if sig.empty or (sig.played | ~sig.pc).any():      # sin jornada siguiente, o ya con alguna hora o algún partido jugado
        return ""
    g = jug[jug.matchday == ult].sort_values(["date", "match_id"])
    if g.empty:
        return ""
    items = ""
    for x in g.itertuples():
        a, b = int(x.fthg), int(x.ftag)

        def fila(t, gol, gana):
            return f"<span class='pz-t{' w' if gana else ''}'>{_img(t, 24)}<b>{e(_corto(t))}</b><em>{gol}</em></span>"
        items += (f"<a class='pz-m' href='#{_sid(x.match_id)}' title='Ver la ficha del partido'>"
                  f"{fila(x.home, a, a > b)}{fila(x.away, b, b > a)}</a>")
    return (f"<section class='pz' aria-label='Resultados de la jornada {ult}'>"
            f"<div class='pz-h'><b>Jornada {ult}</b><span>Los resultados, mientras llega la siguiente</span></div>"
            "<div class='pz-w'><button type='button' class='pz-b p' aria-label='Resultados anteriores' hidden>‹</button>"
            f"<div class='pz-s' tabindex='0'>{items}</div>"
            "<button type='button' class='pz-b n' aria-label='Más resultados' hidden>›</button></div>"
            "<script>(() => { const w = document.currentScript.previousElementSibling, s = w.querySelector('.pz-s'), p = w.querySelector('.pz-b.p'), n = w.querySelector('.pz-b.n');\n"
            "  const ver = () => { p.hidden = s.scrollLeft < 8; n.hidden = s.scrollLeft + s.clientWidth > s.scrollWidth - 8; };\n"
            "  const ir = d => s.scrollBy({left: d * Math.max(200, s.clientWidth - 200), behavior: 'smooth'});\n"
            "  p.addEventListener('click', () => ir(-1)); n.addEventListener('click', () => ir(1));\n"
            "  s.addEventListener('keydown', ev => { if (ev.key === 'ArrowRight') { ir(1); ev.preventDefault(); } if (ev.key === 'ArrowLeft') { ir(-1); ev.preventDefault(); } });\n"
            "  s.addEventListener('scroll', ver, {passive: true}); addEventListener('resize', ver); ver(); })();</script></section>")


CSS_PARON = """
/* franja del parón de Liga F (21/12/2026): los resultados de la última jornada en una fila con scroll-snap */
.pz { margin: 0 0 18px; min-width: 0; }
.jgrid .jd > .lf-nota { order: 12; }
.pz-h { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 12px; margin: 0 0 8px; }
.pz-h b { display: inline-flex; align-items: center; gap: 8px; font: 400 20px/1 var(--titular, "Anton", sans-serif); text-transform: uppercase; letter-spacing: .02em; color: var(--navy); }
.pz-h b::before { content: ""; width: 7px; height: 16px; background: #f0b23e; transform: skewX(-14deg); }
.pz-h span { font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .07em; color: var(--muted); }
.pz-w { position: relative; min-width: 0; }
.pz-s { display: grid; grid-auto-flow: column; grid-auto-columns: 196px; gap: 10px; overflow-x: auto; scroll-snap-type: x mandatory; padding: 2px 2px 10px; scrollbar-width: thin; }
.pz-m { scroll-snap-align: start; display: grid; gap: 0; padding: 6px 0 4px; background: #fff; color: var(--fg); text-decoration: none; border-bottom: 4px solid #f0b23e;
  box-shadow: 0 6px 18px -10px rgba(18,38,58,.45); transition: transform .16s, box-shadow .16s; }
.pz-m:hover, .pz-m:focus-visible { transform: translateY(-2px); box-shadow: 0 12px 22px -12px rgba(18,38,58,.55); }
.pz-t { display: grid; grid-template-columns: 24px minmax(0, 1fr) auto; align-items: center; gap: 8px; min-height: 44px; padding: 0 12px; }
.pz-t + .pz-t { border-top: 1px solid #e3e9ef; }
.pz-t b { font: 500 14px var(--body); color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.pz-t em { font: 400 24px/1 var(--titular, "Anton", sans-serif); font-style: normal; color: var(--muted); min-width: 1ch; text-align: right; }
.pz-t.w b { color: var(--navy); font-weight: 700; } .pz-t.w em { color: var(--navy); }
.pz-b { position: absolute; top: 50%; z-index: 2; width: 40px; height: 44px; margin-top: -27px; border: 0; background: #12263a; color: #fff; font: 700 24px/1 var(--display); cursor: pointer;
  box-shadow: inset 0 -3px 0 #f0b23e, 0 6px 14px -6px rgba(18,38,58,.6); }
.pz-b.p { left: -6px; } .pz-b.n { right: -6px; } .pz-b[hidden] { display: none; }
@media (hover: none), (pointer: coarse) { .pz-b { display: none; } }
@media (max-width: 560px) { .pz-s { grid-auto-columns: 78%; } }
@media (prefers-reduced-motion: reduce) { .pz-m { transition: none; } .pz-m:hover { transform: none; } }
"""


def jornada_view(R, M, Rs, md_def: int) -> str:
    """Devuelve el selector de jornada y los bloques. La franja del parón va dentro de la jornada que va a jugarse (`md_def`)
    y la nota de las probabilidades, solo en las jornadas que las enseñan."""
    from . import ligaf_apuesta as LA
    cur = M[M.season == SEASON]
    tab = _tabla(M)
    now = pd.Timestamp.now(tz=TZ).tz_localize(None)
    # «La apuesta de la jornada» como en Primera y Segunda (18/12/2026), apuntada antes de cada partido
    PK = LA.por_jornada(M, now)
    LA.apuntar(PK, now)
    APUESTA["md"] = PK.get(md_def) or next((PK[m] for m in sorted(PK) if m >= md_def), None)
    PICKS_MID.clear()
    PICKS_MID.update({b["mid"]: b for b in PK.values()})      # la ficha de ese partido enseña su recomendación (20/12/2026)
    blocks = []
    mds = sorted(int(j) for j in cur.matchday.dropna().unique())
    for md in mds:
        g = cur[cur.matchday == md].sort_values("date")
        h = _destacado(M, g[~g.played] if (~g.played).any() else g, tab)
        days, last, cart, con_p = "", None, {}, False
        for x in g.itertuples():
            cart[_sid(x.match_id)] = lambda h_=x.home, a_=x.away, r_=(Rs.get(x.match_id) if x.played else None), \
                b_=(None if x.played else PICKS_MID.get(str(x.match_id))): fila_abre.datos_ligaf(h_, a_, r_, b_)
            dl = _cuando(x, hora=False)
            if dl != last:
                days += ("</div>" if last else "") + f"<h3 class='day' data-day='{x.date:%Y-%m-%d}'>{e(dl)}<em class='rel' hidden></em></h3><div class='fxs'>"
                last = dl
            if x.played:
                days += R.fx_row(_sid(x.match_id), x.time, x.home, x.away, None, x.date, (int(x.fthg), int(x.ftag)))
            else:
                p = _p3(M, x)
                con_p = con_p or bool(p)
                days += R.fx_row(_sid(x.match_id), "Por confirmar" if x.pc else x.time, x.home, x.away, list(p[:3]) if p else None,
                                 x.date, None, ko=None if x.pc else x.ko)
        days += "</div>" if last else ""
        days = fila_abre.marcar(days, cart)      # la fila que se abre en la lista (25/12/2026)
        # «Hora por confirmar» más corta (18/12/2026): el día ya lo dice la cabecera de la jornada
        days = days.replace('<span class="tm pc"><small>Hora</small>por confirmar</span>',
                            '<span class="tm pc" title="Hora por confirmar">Sin hora</span>')
        potd = R.potd_html(PK.get(md), img=_img, nombre=_corto)
        blocks.append(f"<div class='jd' data-jd='{md}' id='jornada-{md}'{'' if md == md_def else ' hidden'}>"
                      f"{paron_html(M) if md == md_def else ''}{hero_html(M, h, tab) if h is not None else ''}{potd}<div class='jdays'>{days}</div>"
                      f"{NOTA_PROB if con_p else ''}</div>")
    opts = "".join(f"<option value='{m}'{' selected' if m == md_def else ''}>Jornada {m}</option>" for m in mds)
    nav = (f"<div class='jnav-w'><button type='button' class='jnow' data-j='{md_def}' hidden>↺ Ir a la actual</button>"
           f"<div class='jnav' role='group' aria-label='Elegir jornada'><button type='button' data-d='-1' aria-label='Jornada anterior'>‹</button>"
           f"<select id='jsel' aria-label='Jornada'>{opts}</select><button type='button' data-d='1' aria-label='Jornada siguiente'>›</button></div></div>")
    return nav, "".join(blocks)


NOTA_PROB = ("<p class='note lf-nota'>Las probabilidades salen de los goles que marca y encaja cada equipo en sus últimos partidos "
             "y de la ventaja de jugar en casa.</p>")


def _ley_lf(h: str) -> str:
    """Leyenda de las zonas de Liga F: Champions (las tres primeras) y descenso (las dos últimas); sin «Europa»."""
    return re.sub(r"<span><i class='z2'></i>[^<]*</span>", "", h)


# --------------------------------------------------------------------------------------------------- ficha del partido
VC_PLAY = "<svg viewBox='0 0 20 20' aria-hidden='true'><path d='M6 4l10 6-10 6z'/></svg>"
VC_SAL = "<svg class='vc-sal' viewBox='0 0 20 20' aria-hidden='true'><path d='M8 4H4v12h12v-4M11 3h6v6M17 3l-8 8'/></svg>"
FH_BAL = "<svg class='fh-bal' viewBox='0 0 20 20' aria-hidden='true'><circle cx='10' cy='10' r='8.2'/><path d='M10 5.6l3.4 2.5-1.3 4h-4.2l-1.3-4z'/></svg>"
FH_PIN = ("<svg class='fh-ic' viewBox='0 0 30 30' aria-hidden='true'><path d='M15 27s-8-8.5-8-14a8 8 0 0 1 16 0c0 5.5-8 14-8 14z'/>"
          "<circle cx='15' cy='13' r='3'/></svg>")


def video_html(x, v: dict | None) -> str:
    """El resumen del canal oficial de Liga F en YouTube, en formato «Pantalla», con la foto del campo."""
    if not v:
        return ""
    cr = lambda t: re.sub(r' data-t="[^"]*"', "", _img(t, 44))
    fn, enc, _ = _foto_campo(x.home, 1, 16 / 9, 16 / 9)
    ph = (f"<span class='vc-ph ft' style=\"{enc}--ft:url(fotos/{fn})\"></span>" if fn
          else f"<span class='vc-ph' style='--cc:{_color(x.home)}'></span>")
    return (f"<a class='vcard' href='https://www.youtube.com/watch?v={e(v['id'])}' target='_blank' rel='noopener' "
            f"aria-label='Ver el resumen {e(x.home)}-{e(x.away)} en YouTube'>{ph}"
            f"<span class='vc-mk'>{cr(x.home)}<b>{int(x.fthg)}<i></i>{int(x.ftag)}</b>{cr(x.away)}</span><span class='vc-pl'>{VC_PLAY}</span>"
            f"<span class='vc-tt'><small>Vídeo oficial<span class='vc-cn'> · Liga F</span></small><b>Ver el resumen</b></span>"
            f"<span class='vc-yt'><span class='vc-ytn'>YouTube</span> {VC_SAL}</span></a>")


def _inc(x, r: dict) -> dict:
    """Los goles, tarjetas y cambios del resumen de ESPN en el formato de report.incidencias."""
    out = {"sub": [], "tj": {}, "gol": {}, "sale": {}, "ev": []}
    lado = {"h": "home", "a": "away"}
    for c in r.get("cambios") or []:
        mn = f"{c['min']}'"
        out["sub"].append((mn, lado[c["s"]], c["in"], c["out"]))
        out["sale"][c["out"]] = mn
        out["ev"].append({"min": mn, "tipo": "sub", "lado": lado[c["s"]], "para": lado[c["s"]], "quien": c["in"], "otro": c["out"]})
    for t in r.get("tarj") or []:
        mn = f"{t['min']}'"
        doble = t["t"] == "r" and any(k == "A" for k, _ in out["tj"].get(t["j"], []))
        out["tj"].setdefault(t["j"], []).append(("A" if t["t"] == "y" else "R", mn))
        out["ev"].append({"min": mn, "tipo": "R" if t["t"] == "r" else "A", "lado": lado[t["s"]], "para": lado[t["s"]], "quien": t["j"], "doble": doble})
    if r.get("ok"):
        for g in r.get("goles") or []:
            mn = g["m"].replace("’", "'")
            out["gol"].setdefault(g["j"], []).append((mn, "pp" if g["pp"] else "g"))
            de = lado[g["s"]]
            out["ev"].append({"min": mn, "tipo": "pp" if g["pp"] else "g", "lado": ("away" if de == "home" else "home") if g["pp"] else de,
                              "para": de, "quien": g["j"], "pen": g["pen"]})
    return out


def _cabecera(M, x, tab_antes: dict, r: dict | None, p) -> str:
    """Cabecera «Estadio» de la ficha, como en Primera: la foto del campo (23/12/2026) y, si no la hay, los colores de los dos clubes."""
    def team(t, side):
        s = tab_antes.get(t)
        gl = []
        if x.played and r and r.get("ok"):
            por: dict = {}
            for g in r["goles"]:
                if (g["s"] == "h") == (side == "h"):
                    nom = "En propia puerta" if g["pp"] else g["j"]
                    por.setdefault(nom, []).append(re.sub(r"'\+(\d+)'?$", r"+\1'", g["m"].replace("’", "'")) + (" (p.)" if g["pen"] else ""))
            gl = [f"{e(n) if n == 'En propia puerta' else _jl(n)}{chr(160) if len(v) == 1 else ' '}<span class='nw'>{', '.join(e(m) for m in v)}</span>" for n, v in por.items()]
        ps = (f"<small class='fh-ps'><em>{s[0]}.ª</em> {s[1]} pts{'<span> antes del partido</span>' if x.played else ''}</small>" if s and s[2] else "")
        gls = "<ul class='fh-gl'>" + "".join(f"<li>{FH_BAL}<span>{g}</span></li>" for g in gl) + "</ul>" if gl else ""
        return (f"<div class='fh-t {side}'>{_img(t, 96)}<div class='fh-tx'><a class='fh-n' href='#{crests.tslug(t)}'><b>{nombres.doble(t)}</b></a>"
                f"{ps}{_chips(M, t, x.date, side).replace("<span class='fm'>", "<span class='fm' aria-label='Sus últimos cinco partidos'>", 1)}{gls}</div></div>")
    dia = _dia(x.date)
    if x.played:
        cen = f"<div class='fh-c'><span class='fh-fin'>Final</span><div class='hsc'>{int(x.fthg)}<i>-</i>{int(x.ftag)}</div><small>{e(dia)}</small></div>"
    elif x.pc:
        cen = (f"<div class='fh-c'><small>Jornada del {x.date.day} de {MESES[x.date.month - 1]}</small><strong class='mvs'>VS</strong>"
               f"<small>Día y hora por confirmar</small></div>")
    else:
        iso = f"{x.ko.tz_convert('UTC'):%Y-%m-%dT%H:%M:%SZ}"
        cen = (f"<div class='fh-c'><small>{e(dia)}</small><strong class='mvs'>{e(x.time)}</strong>"
               f"<span class='fh-cd' data-ko='{iso}' hidden></span></div>")
    tiles = ""
    if p and not x.played:
        q = LF.pct3(*p[:3]); fav = int(np.argmax(p[:3]))
        labs = [(_img(x.home, 22), _corto(x.home)), ("", "Empate"), (_img(x.away, 22), _corto(x.away))]
        tiles = ("<div class='fh-p3'>" + "".join(f"<div class='fh-p{' fav' if i == fav else ''}' style='--i:{i};--w:{q[i]}'><span>{c}{e(l)}</span>"
                                               f"<b>{q[i]}<small>%</small></b></div>" for i, (c, l) in enumerate(labs)) + "</div>")
    est = _campo_nombre((r or {}).get("estadio"))
    fn, enc, _ = _foto_campo(x.home, 1, 3.4, 0.95)
    lugar = ""
    if est in CAMPO_FOTO:
        lugar = f"<span class='fh-lu'>{FH_PIN}{e(est)}</span>"
        if CAMPO_FOTO[est]:
            from . import fotos
            fn = CAMPO_FOTO[est]
            enc = fotos.estilo(fn, 3.4, 0.95)
    elif est:      # la foto no es de ese campo: el sitio, con la fecha
        cen = cen.replace(f"<small>{e(dia)}</small></div>", f"<small>{e(dia)}</small><small class='fh-en'>{FH_PIN}{e(est)}</small></div>")
    ph = f"<div class='fh-ph ft' style=\"{enc}--ft:url(fotos/{fn})\"></div>" if fn else "<div class='fh-ph lf'></div>"
    mq = ""
    if x.played and r:      # las cifras dentro del marcador (25/12/2026)
        from . import marcador_cifras
        mq = marcador_cifras.atributo_lf(x, r, _inc(x, r), PIDS)
    return (f"<header class='fh{' fh-lf' if x.played else ''}'{mq}>{ph}<div class='fh-in'><div class='fh-top'><span class='fh-j'>Jornada {int(x.matchday)}</span>{lugar}</div>"
            f"<div class='fh-row'>{team(x.home, 'h')}{cen}{team(x.away, 'a')}</div>"
            + (f"<div class='fh-bot'>{tiles}</div>" if tiles else "") + "</div></header>")


def _cifras_partido(R, x) -> str:
    """El partido en cifras: barras enfrentadas con el color de cada club."""
    filas = [("Posesión %", x.hposs, 100 - x.hposs if x.hposs == x.hposs else np.nan), ("Tiros", x.hs, x.as_), ("Tiros a puerta", x.hst, x.ast),
             ("Córners", x.hc, x.ac), ("Paradas", x.hsv, x.asv), ("Faltas", x.hf, x.af), ("Tarjetas", (x.hy or 0) + (x.hr or 0), (x.ay or 0) + (x.ar or 0))]
    out = ""
    for k, a, b in filas:
        if a != a or b != b or a is None or b is None:
            continue
        tot = (a + b) or 1
        fm = lambda v: f"{v:.0f}"
        out += (f"<div class='cmp-r'><span class='va{' w' if a > b else ''}'>{fm(a)}</span><span class='bars'><i class='ba' style='width:{100 * a / tot:.0f}%'></i>"
                f"<i class='bb' style='width:{100 * b / tot:.0f}%'></i></span><span class='vb{' w' if b > a else ''}'>{fm(b)}</span><small>{e(k)}</small></div>")
    if not out:
        return ""
    return f"<div class='cmp-grid' style='{R.cc_style(x.home, x.away)}'>{R.cmp_head(x.home, x.away)}{out}</div><p class='note'>Datos de ESPN.</p>"


def _sin_ceros(h: str) -> str:
    """«En casa esta temporada: 0 victorias, 1 empate y 2 derrotas» → «En casa esta temporada: 1 empate y 2 derrotas»."""
    def f(m):
        partes = [x for x in re.split(r", | y ", m.group(2)) if not x.startswith("0 ")]
        if not partes:
            return m.group(0)
        return m.group(1) + (partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + " y " + partes[-1])
    return re.sub(r"((?:En casa|Fuera) esta temporada: )(\d+ \w+(?:, \d+ \w+)* y \d+ \w+)", f, h)


def _linea_movil(h: str) -> str:
    """En el móvil (unos 340 px de tira) un nombre largo a mitad de partido se salía por la derecha: el nombre de pila va
    en `.lf-nom` (se esconde en el móvil) y, si con el apellido tampoco cabe hacia la derecha, se escribe hacia la izquierda
    (`izm`, como hace la tira con los del final)."""
    def nombre(m):
        t = m.group(2)
        p = t.split(" ", 1)
        return m.group(1) + (f"<span class='lf-nom'>{p[0]} </span>{p[1]}" if len(p) == 2 else t) + "</a>"
    h = re.sub(r"(<a class='pl' href='[^']*'>)([^<]*)</a>", nombre, h)

    def lado(m):
        cl, pos, resto = m.group(2), float(m.group(3)), m.group(4)
        n = len(re.sub(r"<span class='lf-nom'>.*?</span>|<[^>]+>", "", resto.split("<em", 1)[0]))
        cl = cl.replace(" izm", "")
        for w in ((n * 7.4 + 64) / 3.4, (n * 7.4 + 30) / 3.4):     # con el marcador y, si no cabe, sin él
            if pos + w <= 100 or pos - w >= 0:
                break
        else:
            cl += " lf-apr"                                        # ni así: se quita el marcador de la etiqueta
        if pos + w > 100 and (pos - w >= 0 or pos > 50):
            cl += " izm"
        return f"{m.group(1)}{cl}' style='--x:{m.group(3)}{resto}"
    return re.sub(r"(<span class='lp-e lp-[gr])([^']*)' style='--x:([\d.]+)(.*?</span></span>)", lado, h)


def _onces(x, r: dict) -> str:
    def col(s, t):
        J = [j for j in r.get("jug") or [] if j["s"] == s]
        tit = sorted([j for j in J if j["tit"]], key=lambda j: {"G": 0}.get(j["pos"], 1))
        if not tit:
            return ""
        sale = {str(c.get("pout")): c.get("min") for c in r.get("cambios") or [] if c.get("s") == s}
        def cambio(j):
            m = sale.get(str(j["pid"]))
            if m is None:
                return ""
            return (f"<span class='lf-sb' title='Cambiada en el {m}'><svg viewBox='0 0 16 16' aria-hidden='true'><circle cx='8' cy='8' r='7' "
                    f"fill='#fff' stroke='rgba(0,0,0,.45)'/><path d='M5 8h6M8.5 5.5 11 8l-2.5 2.5' fill='none' stroke='#d7261e' stroke-width='1.8' "
                    f"stroke-linecap='round' stroke-linejoin='round'/></svg>{e(str(m))}{'' if str(m).endswith(chr(39)) else chr(39)}</span>")
        li = "".join(f"<li><b>{e(str(j['d']))}</b>{_jl(j['j'])}{'<i class=lu-g title=Gol></i>' * j['g']}"
                     f"{'<i class=lu-ta title=Amarilla></i>' if j['y'] else ''}{'<i class=lu-tr title=Roja></i>' if j['r'] else ''}{cambio(j)}</li>" for j in tit)
        return f"<div><h4>{_img(t, 18)}{e(_corto(t))}</h4><ol class='lf-xi'>{li}</ol></div>"
    a, b = col("h", x.home), col("a", x.away)
    return f"<div class='lf-xis'>{a}{b}</div>" if a or b else ""


def _campo(R, x, r: dict, inc: dict) -> str:
    """Los dos onces dibujados en el campo (en el móvil, en vertical) con sus goles, tarjetas y cambios, como en Primera."""
    xi = {sd: [(j["pid"], j.get("pos") or "") for j in r.get("jug") or [] if j["s"] == s and j["tit"]] for sd, s in (("home", "h"), ("away", "a"))}
    if len(xi["home"]) != 11 or len(xi["away"]) != 11:
        return ""
    names = {j["pid"]: j["j"] for j in r.get("jug") or []}
    fo = r.get("formacion") or {}
    fm = {"home": fo.get("h"), "away": fo.get("a")}
    uid = "lf" + str(x.match_id)[-6:]
    try:
        cap = " · ".join(f"{e(_corto(t))}{(' ' + e(f)) if f else ''}" for t, f in ((x.home, fm["home"]), (x.away, fm["away"])))
        return (f"<div class='lu-h'>{R.lineup_stadium_svg(x.home, x.away, xi, names, fm, uid, inc)}</div>"
                f"<div class='lu-v'>{R.pitch_svg(R._Names(names), xi, x.home, x.away, fm, tag='m' + uid, inc=inc)}</div>"
                f"<p class='lu-cap'>{cap}</p>")
    except Exception as ex:
        print(f"[aviso] once en el campo {x.home}-{x.away}: {ex}")
        return ""


def _forma(M, t, before) -> str:
    g = M[M.played & ((M.home == t) | (M.away == t)) & (M.date < before)].tail(5).iloc[::-1]
    li = ""
    for x in g.itertuples():
        gf, ga, k = _res(x, t)
        enl = f"href='#{_sid(x.match_id)}'" if x.season == SEASON else ""
        tag = "a" if enl else "span"
        li += (f"<li><{tag} {enl} class='lf-fr'><i class='f{k}' aria-label='{ {'G': 'Ganó', 'E': 'Empató', 'P': 'Perdió'}[k]}'>{ {'G': 'V', 'E': 'E', 'P': 'D'}[k]}</i>"
               f"<span class='d'>{x.date:%d/%m}</span><span class='l'>{e(_corto(x.home))} <b>{int(x.fthg)}-{int(x.ftag)}</b> {e(_corto(x.away))}</span></{tag}></li>")
    return f"<div><h4>{_img(t, 20)}{e(_corto(t))}</h4><ul class='lf-r'>{li}</ul></div>" if li else ""


def _cara(M, x) -> str:
    H, A = x.home, x.away
    g = M[M.played & (M.date < x.date) & (((M.home == H) & (M.away == A)) | ((M.home == A) & (M.away == H)))]
    if g.empty:
        return "<p class='note'>No se habían cruzado en Liga F en las dos últimas temporadas.</p>"
    gan = lambda y: y.home if y.fthg > y.ftag else (y.away if y.ftag > y.fthg else None)
    wh = sum(gan(y) == H for y in g.itertuples()); wa = sum(gan(y) == A for y in g.itertuples()); de = len(g) - wh - wa
    bal = (f"<div class='h2x-b'><div class='h2x-s h'>{_img(H, 30)}<b>{wh}</b><span>{'victoria' if wh == 1 else 'victorias'}</span></div>"
           f"<div class='h2x-s x'><b>{de}</b><span>{'empate' if de == 1 else 'empates'}</span></div>"
           f"<div class='h2x-s a'><span>{'victoria' if wa == 1 else 'victorias'}</span><b>{wa}</b>{_img(A, 30)}</div></div>"
           f"<div class='h2x-bar' aria-hidden='true'><i class='h' style='flex:{wh}'></i><i class='x' style='flex:{de}'></i><i class='a' style='flex:{wa}'></i></div>"
           f"<p class='h2x-n'>{len(g)} {'partido' if len(g) == 1 else 'partidos'} de Liga F desde {g.iloc[0].date.year}</p>")
    rows = ""
    for y in g.iloc[::-1].head(6).itertuples():
        wn = gan(y)
        sc = f"<span class='h2x-sc'>{int(y.fthg)}<i>-</i>{int(y.ftag)}</span>"
        if y.season == SEASON:
            sc = f"<a class='h2x-sc' href='#{_sid(y.match_id)}'>{int(y.fthg)}<i>-</i>{int(y.ftag)}</a>"
        rows += (f"<li><span class='h2x-d'>{y.date:%d/%m/%y}</span><span class='h2x-t h{' w' if wn == y.home else ''}'>{e(_corto(y.home))}{_img(y.home, 20)}</span>"
                 f"{sc}<span class='h2x-t a{' w' if wn == y.away else ''}'>{_img(y.away, 20)}{e(_corto(y.away))}</span></li>")
    return f"<div class='h2x'>{bal}<ul class='h2x-l'>{rows}</ul></div>"


def _espera(x, p) -> str:
    ph, pd_, pa, lh, la = p
    P = lambda l, k: math.exp(-l) * l ** k / math.factorial(k)
    best = max(((i, j) for i in range(6) for j in range(6)), key=lambda ij: P(lh, ij[0]) * P(la, ij[1]))
    pb = P(lh, best[0]) * P(la, best[1])
    o25 = 1 - sum(P(lh, i) * P(la, j) for i in range(3) for j in range(3) if i + j <= 2)
    btts = (1 - P(lh, 0)) * (1 - P(la, 0))
    c = lambda v: f"{v:.1f}".replace(".", ",")
    kp = [(f"{c(lh)} – {c(la)}", "Goles esperados", f"{_corto(x.home)} – {_corto(x.away)}"),
          (f"{best[0]}-{best[1]}", "Marcador más probable", f"{100 * pb:.0f} %"),
          (f"{100 * o25:.0f} %", "Más de 2,5 goles", ""), (f"{100 * btts:.0f} %", "Ambos marcan", "")]
    return ("<div class='kp-row'>" + "".join(f"<div class='kp1'><span class='kp-l'>{e(l)}</span><b>{v}</b><small>{e(s)}</small></div>" for v, l, s in kp)
            + "</div><p class='note'>Con los goles que marca y encaja cada equipo en sus últimos partidos y la ventaja de jugar en casa.</p>")


def _ida_linea(M, x) -> str:
    """La ida (o la vuelta) como una línea dentro de «Cara a cara», no un bloque aparte (20/12/2026)."""
    o = M[(M.season == SEASON) & (M.home == x.away) & (M.away == x.home)]
    if o.empty:
        return ""
    y = o.iloc[0]
    lab = "La ida" if y.date < x.date else "La vuelta"
    if y.played:
        txt = (f"{e(_corto(y.home))} <b>{int(y.fthg)}-{int(y.ftag)}</b> {e(_corto(y.away))} · {e(_dia(y.date))} · jornada {int(y.matchday)}")
    elif y.pc:
        txt = f"{e(_corto(y.home))} – {e(_corto(y.away))} · jornada {int(y.matchday)} · día y hora por confirmar"
    else:
        txt = f"{e(_corto(y.home))} – {e(_corto(y.away))} · {e(_dia(y.date))} · jornada {int(y.matchday)}"
    return f"<a class='lf-idl' href='#{_sid(y.match_id)}'><small>{lab}</small><span>{txt}</span><i class='fl'>→</i></a>"


_LETRAS = ["ningún", "un", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve"]


def _en_letra(n: int, sing: str, plur: str, fem: bool = False) -> str:
    """«una victoria», «ningún empate», «ocho porterías»: del uno al nueve en letra dentro de un texto (regla del proyecto)."""
    n = int(n)
    if n > 9:
        return f"{n} {plur}"
    w = _LETRAS[n]
    if fem:
        w = {"ningún": "ninguna", "un": "una"}.get(w, w)
    return f"{w} {sing if n in (0, 1) else plur}"


def _resumen_llegada(M, x) -> str:
    """Una frase para «Cómo llegaban» plegado: cuántas victorias, empates y derrotas traía cada uno en sus cinco últimos."""
    def cuenta(t):
        g = M[M.played & ((M.home == t) | (M.away == t)) & (M.date < x.date)].tail(5)
        k = [_res(y, t)[2] for y in g.itertuples()]
        if not k:
            return ""
        v, em, d = k.count("G"), k.count("E"), k.count("P")
        return (f"{_el(t, True)}, {_en_letra(v, 'victoria', 'victorias', True)}, {_en_letra(em, 'empate', 'empates')} "
                f"y {_en_letra(d, 'derrota', 'derrotas', True)}")
    h, a = cuenta(x.home), cuenta(x.away)
    low = lambda z: z[:1].lower() + z[1:]
    return f"En los cinco partidos anteriores: {low(h)}; {low(a)}." if h and a else ""


PICKS_MID: dict = {}      # la apuesta de la jornada de cada partido que la lleva: {id del partido: apuesta}


def _rec_lf(b: dict) -> str:
    """«Nuestra recomendación» de la ficha de Liga F: la misma pieza que la de Primera (apuesta en Anton, cuota en etiqueta ámbar)
    y, si hay motivo, su «Más info»."""
    cuota = f"{b['odds']:.2f}".replace(".", ",")
    mas = (f"<details class='rc-mi'><summary>Más info</summary><div class='rc-mx'><p>{e(b['porque'])}</p></div></details>" if b.get("porque") else "")
    row = (f"<div class='rc-r p'><span class='rc-t'>La recomendada</span><b><span>{e(b['label'])}</span></b>"
           f"<span class='rc-res'><span class='rc-cu'>Cuota estimada<b>{cuota}</b></span></span>{mas}</div>")
    return f"<div class='rc-card rc-done'>{row}</div>"


def _quita_forma_repetida(h: str) -> str:
    """«Últimos 5 partidos: nueve goles a favor y 10 en contra» repite la lista de la forma que va debajo: fuera la frase."""
    return re.sub(r"<li>(?:(?!</li>).)*?ltimos (?:5|cinco) partidos(?:(?!</li>).)*?</li>", "", h, flags=re.S)


def ficha(R, M, x, Rs: dict, vids: dict) -> str:
    from .tema import pleg as _pleg
    r = Rs.get(x.match_id) if x.played else None
    tab_antes = _tabla(M, x.date)
    p = None if x.played else _p3(M, x)
    out, n = [], 1
    lleg = _sin_ceros(_quita_forma_repetida((R.llegan_html(x.home, x.away, x.date, n=4, bare=True) or "").replace("Su máximo goleador:", "Su máxima goleadora:")))
    fo = _forma(M, x.home, x.date) + _forma(M, x.away, x.date)
    forma_html = (f"<div class='lf-fo'>{fo}</div><p class='note'>Sus últimos cinco partidos de liga antes de este. Pulsa uno para verlo.</p>") if fo else ""
    ida = _ida_linea(M, x)
    cara = _cara(M, x) + (f"<div class='lf-idw'>{ida}</div>" if ida else "")
    if x.played:
        v = video_html(x, vids.get(x.match_id))
        lp = c = on = pcb = ""
        if r:
            inc = _inc(x, r)
            try:      # «Los onces» en el campo, como en Primera
                from . import partido_campo as PC
                pcb = PC.bloque_lf(R, x, r, inc)
            except Exception as ex:
                print(f"[aviso] el partido en el campo {x.home}-{x.away}: {ex}")
                pcb = ""
            if not pcb:       # sin once: la línea y los onces de antes
                try:
                    from . import fichas_extra as FX
                    lp = _linea_movil(FX.linea_html(x, inc, _jl))
                except Exception as ex:
                    print(f"[aviso] línea del partido {x.home}-{x.away}: {ex}")
                    lp = ""
                from . import marcador_cifras
                c = "" if marcador_cifras.hay(x, lf=True) else _cifras_partido(R, x)      # las cifras van en la cabecera (25/12/2026)
                on = _campo(R, x, r, inc) or _onces(x, r)   # 18/12/2026: los onces en el campo, como en Primera
        # 20/12/2026: en el ordenador el vídeo va al lado de «El partido en cifras» (como en Primera va junto al texto de «Cómo fue»)
        vid = R._cap("", "Cómo fue", f"<div class='lf-vid'>{v}</div>", "ax-hero") if v else ""
        cif = R._cap(n, "El partido en cifras", c) if c else ""
        if c:
            n += 1
        if vid and cif:
            out.append(f"<div class='lf-duo'>{vid}{cif}</div>")
        else:
            out.append(vid or cif)
        if pcb:
            from . import partido_campo as PC
            out.append(PC.seccion(R, pcb, x.match_id, n)); n += 1
        if lp:
            out.append(R._cap(n, "La línea del partido", lp)); n += 1
        if on:
            out.append(R._cap(n, "Los onces", on + R.lu_cambios(x.home, x.away, inc))); n += 1
        # lo de antes del partido, en un solo bloque «Cómo llegaban» plegado al final
        antes = (f"{lleg}" + (f"<h4 class='an-h lf-sub'>La forma</h4>{forma_html}" if forma_html else "")
                 + f"<h4 class='an-h lf-sub'>Cara a cara</h4>{cara}")
        out.append(R._cap(n, "Cómo llegaban", _pleg("Ver cómo llegaban", antes, _resumen_llegada(M, x)))); n += 1
    else:
        # sin jugar, como en Primera: lo que esperamos arriba; «Cómo llegan» con la forma debajo; «Cara a cara» con la vuelta dentro
        if p:
            out.append(R._cap(n, "Lo que esperamos", _espera(x, p))); n += 1
            b = PICKS_MID.get(x.match_id)
            if b:
                out.append(R._cap(n, "Nuestra recomendación", _rec_lf(b), "ax-rec")); n += 1
        if lleg or forma_html:
            out.append(R._cap(n, "Cómo llegan", lleg + (f"<h4 class='an-h lf-sub'>La forma</h4>{forma_html}" if forma_html else ""))); n += 1
        out.append(R._cap(n, "Cara a cara", cara)); n += 1
    return (f"<section class='detail{' jugada' if x.played else ''}' id='{_sid(x.match_id)}' style='{R.cc_style(x.home, x.away)}' hidden>"
            f"<a class='back' href='#inicio'><i class='fl'>←</i> Todos los partidos</a>{_cabecera(M, x, tab_antes, r, p)}"
            f"<div class='ax'>{''.join(out)}</div><a class='back' href='#inicio'><i class='fl'>←</i> Todos los partidos</a></section>")


# --------------------------------------------------------------------------------------------------- equipos
ICO_CASA = ('<svg class="ico" viewBox="0 0 16 16" aria-label="en casa" role="img"><path d="M2 7.5 8 2.5l6 5V14H10v-4H6v4H2z" '
            'fill="currentColor"/></svg>')


def tarjeta(M, t, tab) -> str:
    s = tab.get(t)
    hoy = pd.Timestamp.now(tz=TZ).tz_localize(None) + pd.Timedelta(days=1)
    chips = _chips(M, t, hoy, "a")
    nx = M[(M.season == SEASON) & ~M.played & ((M.home == t) | (M.away == t))].head(1)
    prox = ""
    if len(nx):
        r = nx.iloc[0]
        casa = r.home == t
        prox = f"<span class='nx'>Próximo: <b>{e(_corto(r.away if casa else r.home))}</b> · {'en casa' if casa else 'fuera'}</span>"
    fn, enc, _ = _foto_campo(t, 1, 1.88, 1.88)
    ph = (f"<span class='ph ft' style=\"{enc}--ft:url(fotos/{fn})\"></span>" if fn
          else f"<span class='ph lf' style='background:linear-gradient(135deg,{_color(t)},#0e1a26 80%)'></span>")
    return (f"<a class='tm-c' href='#{crests.tslug(t)}'>{ph}<span class='p'>{s[0]}</span><span class='bd'>{_img(t, 64)}<b>{nombres.doble(t)}</b>"
            f"<span class='m'><em>{s[1]}</em> pts · {s[2]} PJ</span>{chips}{prox}</span></a>")


_AF: dict = {}   # «A favor y en contra» de la liga, calculado una vez por compilación


def team_page(R, M, t, tab, ps: pd.DataFrame) -> str:
    m = M[(M.season == SEASON) & ((M.home == t) | (M.away == t))].sort_values("date")
    pl = m[m.played]
    s = tab[t]
    g_ = sum(_res(x, t)[2] == "G" for x in pl.itertuples()); e_ = sum(_res(x, t)[2] == "E" for x in pl.itertuples()); p_ = len(pl) - g_ - e_
    gf = sum(_res(x, t)[0] for x in pl.itertuples()); gc = sum(_res(x, t)[1] for x in pl.itertuples())
    hoy = pd.Timestamp.now(tz=TZ).tz_localize(None) + pd.Timedelta(days=1)
    nx = m[~m.played].head(1)
    nx_html = ""
    if len(nx):
        r = nx.iloc[0]
        riv = r.away if r.home == t else r.home
        casa = r.home == t
        nx_html = (f"<a class='tm-nx' href='#{_sid(r.match_id)}'><span class='tm-nx-l'>Próximo partido</span>"
                   f"<span class='tm-nx-m'>{_img(riv, 34)}<b>{e(_corto(riv))}</b></span>"
                   f"<span class='tm-nx-d'>{R.ICO_CASA if casa else R.ICO_AVION} {'En casa' if casa else 'Fuera'} · {e(_cuando(r) if r.pc else _dia(r.date) + ', ' + f'{r.date:%H:%M}')}</span>"
                   f"<span class='tm-nx-go'>Ver el partido <i class='fl'>→</i></span></a>")
    pl_ = lambda n, a, b: f"{n} {a if n == 1 else b}"
    # el campo donde más ha jugado en casa: el último podía ser una excepción (el Athletic en San Mamés, el Barça en el Camp Nou)
    campos = [c for mid in pl[pl.home == t].match_id if (c := _campo_nombre((LF.resumenes().get(mid) or {}).get("estadio")))]
    est = max(dict.fromkeys(campos), key=campos.count) if campos else ""
    meta = f"<p class='tm-meta nojust'>Juega en: <b>{e(est)}</b></p>" if est else ""
    fn, enc, _ = _foto_campo(t, 3, 6.5, 2.0)     # como en Primera: la tercera foto del campo
    head = (f"<header class='tm-h {'ft' if fn else 'lf-tmh'}' style='--c:{_color(t)}{f';{enc}--ft:url(fotos/{fn})' if fn else ''}'>{_img(t, 72)}<div class='tm-hi'><h2>{nombres.doble(t)}</h2>{meta}"
            "<p>" + nombres.sin_cero(f"{s[0]}.ª · {s[1]} puntos · {pl_(g_, 'victoria', 'victorias')}, {pl_(e_, 'empate', 'empates')}, {pl_(p_, 'derrota', 'derrotas')} · goles {gf}-{gc}") + "</p>"
            f"{_chips(M, t, hoy, 'a')}</div>{nx_html}</header>")
    out = [head]
    # sus partidos: la tira de la temporada
    cas, pts_, jug_, nx_ = "", 0, 0, False
    for r in m.sort_values(["matchday", "date"]).itertuples():
        home = r.home == t
        riv = r.away if home else r.home
        md = f"J{int(r.matchday)}"
        if r.played:
            a, b, k = _res(r, t)
            pts_ += {"G": 3, "E": 1, "P": 0}[k]; jug_ += 1
            pal = {"G": "Ganó", "E": "Empató", "P": "Perdió"}[k]
            cls, txt = f"tz r{k}", f"{a}-{b}"
            tit = f"{md} · {pal} {a}-{b} {'contra ' + _el(riv) if home else 'en el campo ' + _del(riv)} ({r.date:%d/%m})"
        else:
            cls, txt = "tz pend" + ("" if nx_ else " nx"), f"{r.date:%d/%m}"
            tit = f"{md} · {'Próximo partido: ' if not nx_ else ''}{_corto(riv)}, {'en casa' if home else 'fuera'} ({r.date:%d/%m})"
            nx_ = True
        cas += (f"<a class='{cls}' href='#{_sid(r.match_id)}' title='{e(tit)}' aria-label='{e(tit)}'><small>{md}</small>{_img(riv, 26)}"
                f"<b>{txt}</b><em>{R.ICO_CASA if home else R.ICO_AVION}</em></a>")
    cab = (f"<div class='tz-sum'><span><b>{jug_}</b> {'jugado' if jug_ == 1 else 'jugados'}</span><span><b>{pts_}</b> puntos</span>"
           f"<span><b>{len(m) - jug_}</b> por jugar</span><span class='tz-ley'><i class='rG'></i>Victoria <i class='rE'></i>Empate "
           f"<i class='rP'></i>Derrota <i class='pend'></i>Por jugar</span></div>")
    partidos_cap = R._cap("", "Sus partidos", f"{cab}<div class='tz-row' style='--n:{(len(m) + 1) // 2}'>{cas}</div>"
                          "<p class='note'>Su marcador va primero. Pulsa una casilla para ver el partido.</p>")
    # el equipo en 30 segundos: cifras por partido con su puesto en la liga
    cur = M[(M.season == SEASON) & M.played]
    def media(team, f):
        v = [f(x, x.home == team) for x in cur.itertuples() if team in (x.home, x.away)]
        v = [y for y in v if y == y and y is not None]
        return sum(v) / len(v) if v else np.nan
    K = [("Goles a favor", lambda x, h: x.fthg if h else x.ftag, True, 1), ("Goles en contra", lambda x, h: x.ftag if h else x.fthg, False, 1),
         ("Posesión", lambda x, h: x.hposs if h else 100 - x.hposs, True, 0), ("Tiros por partido", lambda x, h: x.hs if h else x.as_, True, 1),
         ("Tiros a puerta", lambda x, h: x.hst if h else x.ast, True, 1), ("Córners a favor", lambda x, h: x.hc if h else x.ac, True, 1)]
    eqs = list(tab)
    kp = ""
    for lab, f, mas, d in K:
        vals = {q: media(q, f) for q in eqs}
        v = vals.get(t)
        if v != v:
            continue
        rk = 1 + sum((w > v) if mas else (w < v) for w in vals.values() if w == w)
        fm = f"{v:.{d}f}".replace(".", ",") + (" %" if lab == "Posesión" else "")
        kp += f"<div class='kp1'><span class='kp-l'>{e(lab)}</span><b>{fm}</b><small>{rk}.º de {len(eqs)}</small></div>"
    fr = []
    if len(pl):
        fr.append(f"{s[0]}.ª con {s[1]} puntos en {s[2]} partidos.")
        cero = sum(1 for x in pl.itertuples() if _res(x, t)[1] == 0)
        if cero:
            fr.append(f"{_en_letra(cero, 'portería', 'porterías', True).capitalize()} a cero.")
        q = nombres.un_nombre(ps[ps.team == t]).groupby("player").totalGoals.sum().sort_values(ascending=False)
        if len(q) and q.iloc[0] > 0:
            fr.append(f"Su máxima goleadora: **{q.index[0]}**, con {_en_letra(int(q.iloc[0]), 'gol', 'goles')}.")
    body = (f"<div class='ax-plan'>{R._vinetas(fr)}</div>" if fr else "") + (f"<div class='kp-row'>{kp}</div><p class='note'>Media por partido de la temporada y puesto en la liga.</p>" if kp else "")
    body = re.sub(r"<b>([^<]+)</b>, con", lambda mm: f"{_jl(html.unescape(mm.group(1)))}, con", body)
    if body:      # 20/12/2026: «El equipo en 30 segundos» arriba del todo, antes que «Sus partidos»
        out.append(R._cap("", "El equipo en 30 segundos", body, "ax-hero"))
    out.append(partidos_cap)
    casa_fuera_en_tabla = False
    af_body = ""      # 21/12/2026 (P21): «A favor y en contra» va después de «La plantilla» y con «En casa y fuera» dentro
    try:      # «A favor y en contra» (C, 19/12/2026): con las cifras de equipo de ESPN que hay en Liga F
        from . import afavor as _af
        from .tema import pleg as _pleg
        if "d" not in _AF:
            _AF["d"] = _af.desde_ligaf(M, _resumenes())
        af_ = _af.tabla_equipo_html(t, _AF["d"])
        if af_:
            # 20/12/2026: «Lo que más destaca» a la vista y la tabla plegada
            dest = _af.destacados_equipo(_AF["d"], t, lambda q: _el(q, True))
            lead = ("<div class='af-lead'><h4>Lo que más destaca</h4>" + "".join(f"<p>{z}</p>" for z in dest) + "</div>") if dest else ""
            af_body = lead + _pleg("Ver la tabla completa", af_)
            casa_fuera_en_tabla = "data-af='c:h'" in af_ and "data-af='c:a'" in af_
    except Exception as ex:
        print(f"[aviso] a favor y en contra de {t}: {ex}")
    n = 1
    plant_cap = ""
    # la plantilla (las que han jugado esta temporada, de las actas de ESPN)
    g = nombres.un_nombre(ps[ps.team == t])
    if not g.empty:
        a = g.groupby("player_id").agg(j=("player", "last"), pj=("match_id", "nunique"), tit=("starter", "sum"), mins=("minutes", "sum"),
                                       goles=("totalGoals", "sum"), asis=("goalAssists", "sum"), pos=("pos", list))
        a["grp"] = [_posicion(v) for v in a.pos]
        def lider(col, lab, uni):
            x = a[a[col] > 0].sort_values([col, "mins"], ascending=[False, True])
            if x.empty:
                return ""
            pid, v = x.index[0], int(x[col].iloc[0])
            otros = ", ".join(f"{y.j} {int(getattr(y, col))}" for y in x.iloc[1:3].itertuples())
            return (f"<a class='ld' href='#j/{e(pid)}'><span class='ld-n'><b>{v}</b><small>{e(uni)}</small></span>"
                    f"<span class='ld-t'><small>{e(lab)}</small><b>{e(x.j.iloc[0])}</b>"
                    + (f"<span class='ld-o'>Después: {e(otros)}</span>" if otros else "") + "</span></a>")
        lideres = lider("goles", "Máxima goleadora", "goles") + lider("asis", "Más asistencias", "asistencias")
        NOM = {"POR": "Porteras", "DEF": "Defensas", "MED": "Centrocampistas", "DEL": "Delanteras", "": "Otras"}
        grupos = ""
        for gk in ("POR", "DEF", "MED", "DEL", ""):
            x = a[a.grp == gk].sort_values(["mins", "tit"], ascending=False)
            if x.empty:
                continue
            cards = ""
            for pid, y in x.iterrows():
                ex = " · ".join(z for z in [f"{int(y.goles)} {'gol' if y.goles == 1 else 'goles'}" if y.goles else "",
                                            f"{int(y.asis)} asist." if y.asis else ""] if z)
                tt = (f"{int(y.pj)} {'partido' if y.pj == 1 else 'partidos'}, "
                      + (f"{int(y.tit)} de titular" if y.tit else ("de suplente" if y.pj == 1 else "todos de suplente")))
                cards += (f"<a class='pj' href='#j/{e(pid)}'><span class='pj-t'><b>{e(y.j)}</b><small>{tt}{(' · ' + ex) if ex else ''}</small></span></a>")
            grupos += f"<h4 class='an-h pl-gh'>{NOM[gk]}</h4><div class='pj-grid'>{cards}</div>"
        plant_cap = R._cap(n, "La plantilla", f"<div class='ld-grid'>{lideres}</div>{grupos}<p class='note'>Las que han jugado en Liga F esta temporada, por minutos. Datos de las actas de ESPN.</p>"); n += 1
    # en casa y fuera
    def split(home):
        x = pl[pl.home == t] if home else pl[pl.away == t]
        if x.empty:
            return None
        a_ = (x.fthg if home else x.ftag).astype(float); b_ = (x.ftag if home else x.fthg).astype(float)
        sh = (x.hs if home else x.as_).astype(float)
        return {"Puntos por partido": np.where(a_ > b_, 3, np.where(a_ == b_, 1, 0)).mean(), "Goles a favor": a_.mean(),
                "Goles en contra": b_.mean(), "Tiros por partido": sh.mean(), "n": len(x)}
    H, A = split(True), split(False)
    if H and A and not casa_fuera_en_tabla:     # 20/12/2026: si la tabla de arriba ya trae «En casa» y «Fuera», este bloque la repite
        cmp_ = ""
        for k in ("Puntos por partido", "Goles a favor", "Goles en contra", "Tiros por partido"):
            a_, b_ = H[k], A[k]
            if a_ != a_ or b_ != b_:
                continue
            low = k == "Goles en contra"
            sa, sb = ((1 / max(a_, .01)), (1 / max(b_, .01))) if low else (a_, b_)
            tot = (sa + sb) or 1
            fm = lambda v: f"{v:.{2 if k.startswith('Puntos') else 1}f}".replace(".", ",")
            cmp_ += (f"<div class='cmp-r'><span class='va{' w' if sa > sb else ''}'>{fm(a_)}</span><span class='bars'><i class='ba' style='width:{100 * sa / tot:.0f}%'></i>"
                     f"<i class='bb' style='width:{100 * sb / tot:.0f}%'></i></span><span class='vb{' w' if sb > sa else ''}'>{fm(b_)}</span><small>{e(k)}</small></div>")
        af_body += ("<h4 class='an-h tm-sub'>En casa y fuera</h4>"
                    + f"<div class='cmp-grid' style='--ch:{R._color_barra(t)};--ca:{R._GRIS_VIS}'><div class='cmp-hd'><span><i class='sw'></i><b>En casa · {H['n']} partidos</b></span>"
                      f"<span class='a'><b>Fuera · {A['n']} partidos</b><i class='sw a'></i></span></div>{cmp_}</div>")
    out.append(plant_cap)
    if af_body:
        out.append(R._cap("", "A favor y en contra", af_body))
    return (f"<section class='detail team' id='{crests.tslug(t)}' data-al='{e(nombres.al(t))}' hidden><a class='back' href='#v-equipos'>← Todos los equipos</a>"
            f"<div class='ax'>{''.join(out)}</div><a class='back' href='#v-equipos'>← Todos los equipos</a></section>")


def sigue_html(M, tab) -> tuple[str, str]:
    """«Sigue a tu equipo»: la misma franja que Primera (navegacion.JS), con su clave propia en el navegador."""
    from . import navegacion as NAV
    teams = sorted(tab, key=lambda t: t.lower())
    hoy = pd.Timestamp.now(tz=TZ).tz_localize(None) + pd.Timedelta(days=1)
    sel = lambda: ("<select class='tu-s' aria-label='Elige tu equipo'><option value=''>Elige equipo…</option>"
                   + "".join(f"<option value='{crests.tslug(t)}'>{e(_corto(t))}</option>" for t in teams) + "</select>")
    tpls = []
    for t in teams:
        s = tab[t]
        sl = crests.tslug(t)
        nx = M[(M.season == SEASON) & ~M.played & ((M.home == t) | (M.away == t))].head(1)
        prox = ""
        if len(nx):
            r = nx.iloc[0]
            casa = r.home == t
            dias = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
            prox = (f"<a class='tu-pr' href='#{_sid(r.match_id)}'><small>Próximo</small><b>{e(_corto(r.away if casa else r.home))}</b>"
                    f"<span>{('semana del ' + str(r.date.day) + ' ' + MESES[r.date.month - 1][:3] + ' · hora por confirmar') if r.pc else f'{dias[r.date.dayofweek]} {r.date.day} {MESES[r.date.month - 1][:3]} · {r.date:%H:%M}'} · {'en casa' if casa else 'fuera'}</span></a>")
        tpls.append(f"<template class='tu-t' data-t='{sl}'><a class='tu-cr' href='#{sl}' aria-label='{e(t)}'>{_img(t, 46)}</a>"
                    f"<div class='tu-i'><small>Tu equipo</small><a class='tu-n' href='#{sl}'>{e(_corto(t))}</a>"
                    f"<div class='tu-d'><strong>{s[0]}.ª</strong> · {s[1]} puntos · {s[2]} partidos</div>{_chips(M, t, hoy, 'h')}</div>{prox}"
                    f"<div class='tu-b'><button type='button' class='tu-c'>Cambiar</button>"
                    f"<button type='button' class='tu-q' aria-label='Dejar de seguir a {e(_corto(t))}'>Quitar</button></div></template>")
    franja = (f"<div class='tu' id='tu-eq' data-k='lab-tu-f' hidden><div class='tu-sel' hidden><span class='tu-l'>Sigue a tu equipo</span>"
              f"{sel()}<button type='button' class='tu-x' aria-label='Cerrar'>×</button></div><div class='tu-on' hidden></div>{''.join(tpls)}</div>{NAV.JS_TU}")
    return franja, f"<div class='tu-eqv'><span class='tu-l'>Tu equipo</span>{sel()}</div>"


# --------------------------------------------------------------------------------------------------- jugadoras
def jugadoras_data(M, ps: pd.DataFrame) -> dict:
    """Lo que necesita la ficha de cada jugadora (se monta en el navegador al abrirla)."""
    info = M.set_index("match_id")
    out = {}
    for pid, g in nombres.un_nombre(ps).groupby("player_id"):
        if not pid:
            continue
        g = g.assign(d=g.match_id.map(info.date)).sort_values("d")
        t = g.team.iloc[-1]
        P = []
        for y in g.itertuples():
            x = info.loc[y.match_id]
            casa = x.home == y.team
            riv = x.away if casa else x.home
            gf, gc = (x.fthg, x.ftag) if casa else (x.ftag, x.fthg)
            P.append([_sid(y.match_id), f"{y.d:%d/%m}", int(x.matchday), riv, int(casa), int(gf), int(gc), int(y.minutes), int(y.starter),
                      int(y.totalGoals), int(y.goalAssists), int(y.yellowCards), int(y.redCards),
                      int(y.saves) if y.saves == y.saves else -1, int(y.goalsConceded)])
        out[str(pid)] = {"n": g.player.iloc[-1], "t": t, "l": _posicion(list(g.pos)), "p": P}
    return out


JUG_JS = r"""<script>
(() => {   // ficha de cada jugadora de Liga F: se monta al abrirla (#j/<id>) con los datos que lleva la página
  const D = window.LF_J || {}, EQ = window.LF_EQ || {};
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const mil = n => String(n).replace(/\B(?=(\d{3})+$)/g, ".");
  const cr = (t, s) => EQ[t] ? `<i class="cr crx crx-${EQ[t][0]}" style="--s:${s}px" aria-hidden="true"></i>` : "";
  const LIN = {POR: "Portera", DEF: "Defensa", MED: "Centrocampista", DEL: "Delantera"};
  window.LabPlayer = {open(id, v) {
    const j = D[id];
    // «Volver» sin origen (enlace directo): a su equipo; con origen lo reescribe show() (LabVuelta, report.py, 22/12/2026)
    const eq0 = j && EQ[j.t];
    const vuelta = eq0 && eq0[3] ? `<a class="back" href="#${esc(eq0[3])}"><i class="fl">←</i> Volver ${esc(eq0[4])}</a>` : `<a class="back" href="#v-equipos"><i class="fl">←</i> Todos los equipos</a>`;
    if (!j) { v.innerHTML = vuelta + "<p class='note'>No tenemos la ficha de esta jugadora.</p>"; if (window.LabVuelta) window.LabVuelta(v); return; }
    const P = j.p, por = j.l === "POR";
    const s = k => P.reduce((a, x) => a + (x[k] > 0 ? x[k] : 0), 0);
    const pj = P.length, tit = s(8), min = s(7), gol = s(9), asi = s(10), am = s(11), ro = s(12), sv = s(13), gc = s(14);
    const cero = P.filter(x => x[7] >= 85 && x[14] === 0).length;
    const cif = por ? [[pj, "partidos"], [mil(min), "minutos"], [sv, "paradas"], [gc, "goles encajados"], [cero, "porterías a cero"]]
                    : [[pj, "partidos"], [tit, "de titular"], [mil(min), "minutos"], [gol, "goles"], [asi, "asistencias"]];
    const eq = EQ[j.t] || ["", j.t, ""];
    const filas = P.slice().reverse().map(x => {
      const r = x[5] > x[6] ? "G" : x[5] === x[6] ? "E" : "P";
      const ex = [x[9] ? "<i class='lu-g' title='Gol'></i>".repeat(Math.min(x[9], 4)) : "", x[10] ? `${x[10]} asist.` : "", x[11] ? "<i class='lu-ta' title='Amarilla'></i>" : "", x[12] ? "<i class='lu-tr' title='Roja'></i>" : "",
                  por && x[13] >= 0 ? `${x[13]} paradas` : ""].filter(Boolean).join(" ");
      return `<a class="lfj-m" href="#${x[0]}"><small>J${x[2]} · ${x[1]}</small><span class="lfj-r">${cr(x[3], 22)}<b>${x[4] ? "" : "en "}${esc((EQ[x[3]] || [0, x[3]])[1])}</b></span>`
        + `<span class="lfj-s r${r}">${x[5]}-${x[6]}</span><span class="lfj-n">${x[8] ? "Titular" : "Suplente"} · ${x[7]}'</span><span class="lfj-x">${ex}</span></a>`;
    }).join("");
    v.innerHTML = `${vuelta}<header class="tm-h lfj-h" style="--c:${eq[2] || "#1b3550"}">${cr(j.t, 72)}<div class="tm-hi"><h2>${esc(j.n)}</h2>`
      + `<p><a class="fh-n" href="#${eq[3] || ""}">${esc(eq[1])}</a>${LIN[j.l] ? " · " + LIN[j.l] : ""}</p></div></header>`
      + `<div class="ax"><section class="axc ax-hero"><header class="axc-h"><h3>La jugadora en cifras</h3></header><div class="lfj-c">${cif.map(c => `<div><b>${c[0]}</b><span>${c[1]}</span></div>`).join("")}</div>`
      + `${am || ro ? `<p class="note">${am} ${am === 1 ? "amarilla" : "amarillas"}${ro ? ` y ${ro} ${ro === 1 ? "roja" : "rojas"}` : ""} esta temporada.</p>` : ""}</section>`
      + `<section class="axc"><header class="axc-h"><span class="axc-n">1</span><h3>Sus partidos</h3></header><div class="lfj-ms">${filas}</div>`
      + `<p class="note">Partidos de Liga F de esta temporada en los que jugó, el último primero. El marcador es el de su equipo.</p></section></div>${vuelta}`;
    if (window.LabVuelta) window.LabVuelta(v);
  }};
})();
</script>"""


# --------------------------------------------------------------------------------------------------- CSS propio
CSS_LF = """
.jmain .apc { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); align-content: start; }
.jmain .apc > h4, .jmain .apc > .apc-n { grid-column: 1 / -1; }
@media (max-width: 700px) { .jmain .apc { grid-template-columns: minmax(0, 1fr); } }
/* 21/12/2026: en el móvil la nota de las probabilidades va al final, no encima del partido de la jornada */
@media (max-width: 960px) { .jgrid > .jmain > .note { order: 12; } }
/* «Partido de la jornada» en el bloque «Estadio» de Primera (18/12/2026): enlace entero, sin subrayado */
/* cabecera de equipo cuando falta la foto: el color del club */
header.tm-h.lf-tmh { background: linear-gradient(110deg, color-mix(in srgb, var(--c) 55%, #0e1a26) 0%, #12263a 48%, #0e1a26 100%) !important; }
header.tm-h .fm { flex-wrap: nowrap; margin-top: 6px; }
a.ph-hero.lf-ph { color: #fff; text-decoration: none; } a.ph-hero.lf-ph:hover { text-decoration: none; }
a.ph-hero.lf-ph .ph-mid .hvs { font: 400 26px var(--titular, var(--display)); color: var(--ambar, #f0b23e); text-transform: lowercase; }
.st-pl.lf-pl .fm { flex-wrap: nowrap; }
a.lh { position: relative; display: block; color: #fff !important; text-decoration: none; padding: 18px 20px 16px; overflow: hidden; isolation: isolate;
  border-bottom: 4px solid var(--ambar, #f0b23e); background: linear-gradient(105deg, var(--ch) 0 30%, transparent 30.2%), linear-gradient(105deg, transparent 69.8%, var(--ca) 70%),
  radial-gradient(120% 160% at 50% 0, #1d4468, #12263a 70%); box-shadow: 0 14px 30px -22px rgba(18,38,58,.55); }
a.lh::after { content: ""; position: absolute; inset: 0; z-index: -1; background: linear-gradient(90deg, rgba(11,24,38,.55), rgba(11,24,38,.86) 30%, rgba(11,24,38,.86) 70%, rgba(11,24,38,.55)); }
a.lh > * { position: relative; }
.lh-lab { display: inline-flex; flex-wrap: wrap; gap: 4px 8px; align-items: center; color: var(--ambar, #f0b23e); font: 700 11.5px var(--display); letter-spacing: .14em; text-transform: uppercase;
  background: rgba(10,22,34,.75); padding: 5px 10px; }
.lh-lab span + span { color: #fff; }
.lh-tt { display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); align-items: center; gap: 10px; margin: 14px 0 12px; text-align: center; }
.lh-tt > div { display: grid; justify-items: center; gap: 6px; min-width: 0; }
.lh-tt b { font: 400 clamp(22px, 3vw, 34px)/1 var(--titular); text-transform: uppercase; overflow-wrap: anywhere; }
.lh-tt small { color: #dbe4ee; font-size: 12.5px; }
.lh-tt > em { font: 400 24px var(--titular); font-style: normal; color: var(--ambar, #f0b23e); }
.lh-tt > em.lh-sc { font-size: clamp(40px, 6vw, 64px); color: #fff; } .lh-tt > em.lh-sc i { color: var(--ambar, #f0b23e); font-style: normal; margin: 0 .08em; }
.lh-p3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; max-width: 520px; margin: 0 auto; }
.lh-p3 span { background: rgba(255,255,255,.12); text-align: center; padding: 6px; font: 600 10.5px var(--display); letter-spacing: .08em; text-transform: uppercase; color: #e3eaf2;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.lh-p3 span b { display: block; font: 400 24px/1 var(--titular); color: #fff; letter-spacing: 0; }
.lh-p3 span.fav { background: #fdf0d3; color: #5c3b04; } .lh-p3 span.fav b { color: #12263a; }
.lh-go { display: block; margin-top: 12px; text-align: right; font: 700 11.5px var(--display); letter-spacing: .14em; text-transform: uppercase; color: var(--ambar, #f0b23e); }
.lh-strip { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.3fr) minmax(0, 1fr); background: #fff; box-shadow: 0 14px 30px -22px rgba(18,38,58,.45); margin-bottom: 14px; }
.lh-strip > div { padding: 10px 12px; display: flex; align-items: center; gap: 8px; font-size: 13px; border-right: 1px solid var(--line); min-width: 0; }
.lh-strip > div:last-child { border: 0; }
.lh-strip small { display: block; font: 700 10px var(--display); letter-spacing: .1em; text-transform: uppercase; color: var(--muted); }
.lh-cc { display: flex; align-items: center; gap: 8px; color: inherit; text-decoration: none; min-width: 0; }
a.lh-cc:hover { background: #f2f6fa; }
.lh-strip .sc2 { font: 400 15px var(--titular); background: var(--navy); color: #fff; padding: 2px 6px; white-space: nowrap; }
@media (max-width: 640px) { .lh-strip { grid-template-columns: minmax(0, 1fr); } .lh-strip > div { border-right: 0; border-bottom: 1px solid var(--line); } a.lh { padding: 14px 12px; } }
.jd > a.lh { margin-top: 0; }
/* móvil, partido jugado (25/12/2026): nombre, puesto y racha de los dos en las mismas filas, a la altura de sus escudos */
@media (max-width: 640px) {
  .fh.fh-lf .fh-row { grid-template-rows: repeat(5, auto); }
  .fh.fh-lf .fh-row > .fh-t { display: grid; grid-template-rows: subgrid; grid-template-columns: minmax(0, 1fr); grid-row: 1 / span 5; justify-items: center; align-content: start; }
  .fh.fh-lf .fh-row > .fh-c { grid-row: 1 / span 5; }
  .fh.fh-lf .fh-t > .fh-tx { display: contents; }
  .fh.fh-lf .fh-t > :is(.cr, .crx) { grid-row: 1; }
  .fh.fh-lf .fh-n { grid-row: 2; align-self: start; justify-self: center; }
  .fh.fh-lf .fh-n b { overflow-wrap: normal; }      /* a 320, la columna es estrecha: la palabra no se parte, sobresale centrada */
  .fh.fh-lf .fh-ps { grid-row: 3; align-self: start; }
  .fh.fh-lf .fh-ps span { display: block; font-size: 11px; }
  .fh.fh-lf .fm { grid-row: 4; justify-self: center; }
  .fh.fh-lf :is(.mq-w, .fh-tx > .fh-gl) { grid-row: 5; align-self: start; }
  .fh.fh-lf .mq-l li { text-wrap: balance; }      /* en las listas de cifras, que el número no caiga solo en otra línea */
}
.fh-c small.fh-en { display: inline-flex; align-items: center; gap: 5px; font-size: 12.5px; margin-top: 3px; } .fh-en .fh-ic { width: 14px; height: 14px; }
@media (max-width: 760px) { .fh-c small.fh-en { font-size: 11.5px; } .fh-en .fh-ic { display: none; } }
/* cabecera de la ficha sin foto: los colores de los dos clubes a los lados */
.fh-ph.lf::before { background: linear-gradient(105deg, var(--ch) 0 22%, transparent 22.2%), linear-gradient(105deg, transparent 77.8%, var(--ca) 78%) !important; opacity: .55 !important; }
.lf-vid .vcard { max-width: 760px; margin: 0 auto; }   /* sin texto al lado, el vídeo ocupa el ancho y va centrado (20/12/2026) */
.lf-fo { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; }
.lf-fo h4, .lf-xis h4 { margin: 0 0 6px; display: flex; align-items: center; gap: 8px; font: 700 14px var(--display); text-transform: uppercase; color: var(--navy); }
.lf-r { list-style: none; margin: 0; padding: 0; }
.lf-r li .lf-fr { display: flex; gap: 10px; align-items: center; padding: 6px 4px; border-bottom: 1px solid #edf0f3; font-size: 13.5px; color: inherit; text-decoration: none; }
.lf-r li a.lf-fr:hover { background: #f2f6fa; }
.lf-r .d { color: var(--muted); font-size: 12px; min-width: 40px; }
.lf-r i { font-style: normal; font: 700 11px var(--display); width: 18px; height: 18px; display: grid; place-items: center; color: #fff; flex: none; }
.lf-r i.fG { background: #1e7a3c; } .lf-r i.fE { background: #6b7783; } .lf-r i.fP { background: #c62828; }
.lf-xis { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; margin-bottom: 12px; }
.lf-xi { margin: 0; padding: 0; list-style: none; display: grid; gap: 2px; }
.lf-xi li { display: flex; align-items: center; gap: 8px; padding: 4px 0; border-bottom: 1px solid #edf0f3; font-size: 13.5px; }
.lf-xi li b { width: 24px; text-align: right; font: 700 12px var(--display); color: var(--muted); }
.lf-xi .lu-g { flex: none; width: 12px; height: 12px; border-radius: 50% !important; background: radial-gradient(circle, #12263a 0 2.4px, #fff 2.8px) !important; box-shadow: inset 0 0 0 1.5px #12263a; display: inline-block; }
.lf-xi .lf-sb { display: inline-flex; align-items: center; gap: 3px; font: 700 11px var(--display); color: #b3261e; }
.lf-xi .lf-sb svg { width: 14px; height: 14px; }
.lf-xi li > a, .lf-xi li > span.nm { margin-right: 2px; }
@media (max-width: 560px) { .lp .lf-nom, .lp .lf-apr .lp-m { display: none; } }
/* «Hora por confirmar» no cabía en la casilla de 46 px de la fila compacta del móvil (17/12/2026) */
@media (max-width: 600px) { html body .fxs > .fx.pc { grid-template-columns: 66px minmax(0, 1fr) auto minmax(0, 1fr); }
  html body .fxs > .fx .tm.pc { font-size: 9.5px; letter-spacing: 0; padding: 0 2px; } }
.lf-xi .lu-ta, .lf-xi .lu-tr, .lfj-x .lu-ta, .lfj-x .lu-tr { display: inline-block; width: 9px; height: 12px; background: #f2c200; } .lf-xi .lu-tr, .lfj-x .lu-tr { background: #c62828; }
@media (max-width: 700px) { .lf-fo, .lf-xis { grid-template-columns: minmax(0, 1fr); } }
/* ficha del partido (20/12/2026): el vídeo al lado de «El partido en cifras» en el ordenador; la vuelta, una línea dentro de «Cara a cara» */
.lf-duo { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 14px; align-items: stretch; }
.lf-duo > .axc { align-content: start; }
.lf-duo .lf-vid .vcard { max-width: none; }
@media (max-width: 900px) { .lf-duo { grid-template-columns: minmax(0, 1fr); } }
.lf-idw { margin-top: 12px; }
a.lf-idl { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 12px; padding: 10px 14px; background: #fff; border-left: 4px solid var(--ambar, #f0b23e);
  box-shadow: 0 1px 2px rgba(18,38,58,.08), 0 10px 24px -20px rgba(18,38,58,.45); color: inherit; text-decoration: none; font-size: 14px; }
a.lf-idl:hover { background: #f2f6fa; }
a.lf-idl small { font: 700 10.5px var(--display); letter-spacing: .12em; text-transform: uppercase; color: var(--muted); flex: none; }
a.lf-idl > span { flex: 1; min-width: 0; } a.lf-idl > span b { font-weight: 700; color: var(--navy); }
a.lf-idl .fl { color: var(--ambar, #f0b23e); font-style: normal; flex: none; }
.lf-sub { margin: 18px 0 8px; } .lf-sub:first-child { margin-top: 0; }
/* tarjeta de Equipos sin foto: la franja de color, más baja; el escudo y el puesto caben igual */
.tm-c .ph.lf { aspect-ratio: auto; height: 84px; }
/* Jornada en el móvil: las dos columnas se sueltan en una sola */
@media (max-width: 960px) { .jgrid { display: flex; flex-direction: column; gap: 14px; } .jgrid > .jmain, .jgrid > .jside { display: contents; } }
/* ficha de jugadora */
.lfj-h .fh-n { color: #fff; }
.lfj-c { display: grid; grid-template-columns: repeat(auto-fit, minmax(110px, 1fr)); gap: 10px; }
.lfj-c div { background: #fff; box-shadow: inset 0 0 0 1.5px #d5dde5; padding: 10px 12px; display: grid; gap: 2px; }
.lfj-c b { font: 400 30px/1 var(--titular); color: var(--navy); } .lfj-c span { font: 600 11px var(--display); text-transform: uppercase; letter-spacing: .06em; color: var(--muted); }
.lfj-ms { display: grid; gap: 4px; }
a.lfj-m { display: grid; grid-template-columns: 92px minmax(0, 1fr) 54px 130px minmax(0, 1fr); align-items: center; gap: 10px; padding: 7px 10px; background: #fff;
  color: inherit; text-decoration: none; box-shadow: inset 0 0 0 1px #e3e9ef; }
a.lfj-m:hover { background: #f2f6fa; }
.lfj-m small { color: var(--muted); font-size: 12px; } .lfj-r { display: flex; align-items: center; gap: 8px; min-width: 0; } .lfj-r b { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.lfj-s { font: 400 16px var(--titular); text-align: center; color: #fff; padding: 2px 0; } .lfj-s.rG { background: #1e7a3c; } .lfj-s.rE { background: #6b7783; } .lfj-s.rP { background: #c62828; }
.lfj-n { font-size: 12.5px; color: var(--muted); } .lfj-x { font-size: 12.5px; display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
@media (max-width: 700px) { a.lfj-m { grid-template-columns: 70px minmax(0, 1fr) 48px; } .lfj-n, .lfj-x { grid-column: 2 / -1; } }
"""


# --------------------------------------------------------------------------------------------------- montaje
def _lineas_temporada(h: str, M: pd.DataFrame, tab: dict) -> str:
    """Temporada, con la regla del 20/12/2026 (lo principal a la vista, el resto plegado): los cinco bloques que eran un título y un
    botón llevan debajo del título una línea con lo principal de lo que esconden. Cada línea sale de los mismos datos que el bloque."""
    from . import temporada_extra as TX
    from . import equipo_extra as EE
    fm = lambda v, d=1: f"{v:.{d}f}".replace(".", ",")
    L = {}
    try:      # calendario: el más duro y el más fácil de lo que queda
        c = EE._ctx(M)
        con = sorted((t for t in c["equipos"] if c["quedan"][t]), key=lambda t: c["rank"][t])
        if len(con) >= 2:
            d, f = con[0], con[-1]
            L["El calendario que le queda a cada equipo"] = (
                f"El más duro es el de {TX._eq(d)}, con rivales de {fm(c['dif'][d], 2)} puntos por partido de media; "
                f"el más fácil, el de {TX._eq(f)} ({fm(c['dif'][f], 2)}).")
    except Exception as ex:
        print(f"[aviso] línea del calendario: {ex}")
    # «Goles y forma» y «Puntos remontados» ya no son bloques de Temporada (son cifras de «Equipos en cifras»), así que sus líneas
    # se quitan; «La liga jornada a jornada» es la temporada con el dedo y no lleva línea.
    for tit, txt in L.items():
        k = f"<h2>{tit}</h2></div>"
        if k in h:
            i = h.find(k) + len(k)
            if not h.startswith("<p class='pl-res'>", i):     # Primera ya trae su línea: no se repite
                h = h[:i] + f"<p class='pl-res'>{txt}</p>" + h[i:]
        else:
            print(f"[aviso] Temporada de Liga F: no encuentro el título «{tit}» para poner su línea")
    return h


# 21/12/2026: Estadísticas son Jugadores · Equipos en cifras · Porteros · Trofeos · En forma · Tiros. Liga F no tiene Trofeos (el Zamora y el
# Zarra son de las ligas de hombres): la carrera del pichichi sale sola (`est-carrera`). Sin goles evitados ni mapa de tiros (ESPN no da
# dónde fue cada tiro ni los tiros de cada portera), esas vistas no salen
_EST_MENU = {"jugadores": "Jugadoras", "equipos": "Equipos", "porteros": "Porteras", "carrera": "Carrera del pichichi", "trofeos": "Trofeos",
             "forma": "En forma", "tiros": "Tiros"}


def _estadisticas_orden(h: str) -> str:
    """Estadísticas de Liga F: el menú de la página con todos los apartados que salen, en su orden y en femenino; lo que Primera
    tiene y aquí no (goles evitados, mapa de tiros) no puede quedar vacío ni a medias."""
    if "id='est-porteros'" not in h and 'id="est-porteros"' not in h:
        print("[aviso] Estadísticas de Liga F: no hay bloque de Porteras")
    elif "Goles evitados" in h or "pt-tabs" in h:
        print("[aviso] Estadísticas de Liga F: «Goles evitados» sale en Liga F; no debería (ESPN no da los tiros de cada portera)")
    if "Mapa de tiros" in h:
        print("[aviso] Estadísticas de Liga F: «Mapa de tiros» sale en Liga F; no debería (ESPN no da dónde fue cada tiro)")
    if "Debajo, la tabla con todas las porteras." in h:
        h = h.replace("Debajo, la tabla con todas las porteras.", "La tabla con todas las porteras, plegada debajo.", 1)
    elif "plegada debajo" not in h:
        print("[aviso] Estadísticas de Liga F: no encuentro la frase «Debajo, la tabla con todas las porteras.»")
    h = re.sub(r"entre los (\d+) jugadoras con", r"entre las \1 jugadoras con", h)
    m = re.search(r"<nav class='st-nav'[^>]*>.*?</nav>", h)
    if m:
        ids = re.findall(r"""<section[^>]*\bid=["']est-([\w-]+)["']""", h[m.end():])
        orden = [k for k in dict.fromkeys(ids) if k in _EST_MENU]
        sin = [k for k in dict.fromkeys(ids) if k not in _EST_MENU]
        if sin:
            print(f"[aviso] Estadísticas de Liga F: apartados sin nombre en el menú: {sin}")
        nav = "<nav class='st-nav' aria-label='Apartados de Estadísticas'>" + "".join(f"<a href='#est-{k}'>{_EST_MENU[k]}</a>" for k in orden) + "</nav>"
        h = h[:m.start()] + nav + h[m.end():]
    else:
        print("[aviso] Estadísticas de Liga F: no encuentro el menú de apartados (st-nav)")
    return h


def _cambia(h: str, pares, donde: str = "", avisa: tuple = ()) -> str:
    """Sustituye en bloque. Las anclas de `avisa` (las que dependen de títulos o textos de Primera) dicen en la compilación si ya no
    se encuentran, para que un cambio de Primera no deje a Liga F en masculino sin que nadie lo vea."""
    for a, b in pares:
        if avisa and a in avisa and a not in h:
            print(f"[aviso] Liga F ({donde}): no encuentro «{a[:60]}» para ponerlo en femenino")
        h = h.replace(a, b)
    return h


# textos de Primera que en Liga F van en femenino o con sus zonas
FEMENINO_EST = [(">Jugadores<", ">Jugadoras<"), (">Porteros<", ">Porteras<"), (">Jugador<", ">Jugadora<"), (">Portero<", ">Portera<"),
                ("Porteros con 540 minutos o más", "Porteras con 540 minutos o más"), ("El de mejor porcentaje de paradas", "La de mejor porcentaje de paradas"),
                ("Los rematadores", "Las rematadoras"), ("Ver los rematadores", "Ver las rematadoras"), ("Ocultar los rematadores", "Ocultar las rematadoras"),
                ("Los más certeros", "Las más certeras"), ("jugadores con 15 tiros o más", "jugadoras con 15 tiros o más"),
                ("Porterías a cero, en partidos que jugó enteros", "Porterías a cero, en partidos que jugó enteros"),
                ("Datos de las actas de cada partido de la temporada.", "Datos de las actas de ESPN de cada partido de la temporada."),
                ("Cómo han ido sumando goles los seis primeros", "Cómo han ido sumando goles las seis primeras"),
                # 18/12/2026 («Liga F como Primera»): lo que aún salía en masculino
                ("la tabla con todos los porteros", "la tabla con todas las porteras"),
                ("Jugadores habituales a los que una amarilla más les cuesta", "Jugadoras habituales a las que una amarilla más les cuesta"),
                (">Goleadores<", ">Goleadoras<"), ("${fx.k ? 'portero' : 'jugador'}", "${fx.k ? 'portera' : 'jugadora'}"),
                ("Busca un ${fx.k", "Busca una ${fx.k"), ('aria-label="Jugador con el que com', 'aria-label="Jugadora con la que com')]
FEMENINO_TODO = [("ordenados por el porcentaje de tiros a puerta que paran", "ordenadas por el porcentaje de tiros a puerta que paran"),
                 ("En ámbar, los tres primeros y los tres últimos.", "En ámbar, las tres primeras y las tres últimas."),
                 (">Los tres primeros<", ">Las tres primeras<"), ("de los seis primeros.", "de las seis primeras."),
                 ("partidos en que marcan los dos", "partidos en que marcan las dos"), ("Ocho primeros", "Ocho primeras"),
                 ("son los de hoy.", "son las de hoy."),
                 ("Jugadores habituales a los que una amarilla más les cuesta", "Jugadoras habituales a las que una amarilla más les cuesta"),
                 ("${fx.k ? 'portero' : 'jugador'}", "${fx.k ? 'portera' : 'jugadora'}"), ("Busca un ${fx.k", "Busca una ${fx.k"),
                 ('aria-label="Jugador con el que com', 'aria-label="Jugadora con la que com'), ("'Ningún portero'", "'Ninguna portera'"),
                 ("la tabla con todos los porteros", "la tabla con todas las porteras"), (">Goleadores<", ">Goleadoras<"),
                 ("POR: 'Portero'", "POR: 'Portera'"), ("DEL: 'Delantero'", "DEL: 'Delantera'"),
                 ("← Volver al jugador", "← Volver a la jugadora"), ("Ver los apercibidos", "Ver las apercibidas")]
# 20/12/2026: posiciones en femenino (el globo de las jugadoras en los onces sale de jugadores.POS, en masculino); con límite
# de palabra para no tocar otras palabras, y solo las posiciones con la inicial en mayúscula (son rótulos, no frases)
POS_FEM = [(re.compile(r"\bPorteros\b"), "Porteras"), (re.compile(r"\bPortero\b"), "Portera"),
           (re.compile(r"\bDelantero centro\b"), "Delantera centro"), (re.compile(r"\bDelanteros\b"), "Delanteras"),
           (re.compile(r"\bDelantero\b"), "Delantera"),
           (re.compile(r"\b(Lateral|Carrilero|Interior) izquierdo\b"), r"\1 izquierda"),
           (re.compile(r"\b(Lateral|Carrilero|Interior) derecho\b"), r"\1 derecha"),
           (re.compile(r"\bExtremo (izquierdo|derecho)\b"), lambda m: "Extrema " + ("izquierda" if m.group(1) == "izquierdo" else "derecha")),
           (re.compile(r"\bExtremo\b"), "Extrema"), (re.compile(r"\bMediocentro defensivo\b"), "Mediocentro defensiva"),
           (re.compile(r"\bapercibidos\b"), "apercibidas")]


def _posiciones_fem(h: str) -> str:
    for rx, rep in POS_FEM:
        h = rx.sub(rep, h)
    return h


_EST_AVISA = tuple(a for a, _ in FEMENINO_EST if a not in {x for x, _ in FEMENINO_TODO})
LIGAF_TEMP = [("Campeón ", "Campeona "), ("Top 4 ", "Champions "), ("de ser campeón", "de ser campeona"),
              ("quedar entre los cuatro primeros", "quedar entre los tres primeros (las plazas de la Champions)")]


def _pases(M: pd.DataFrame, Rs: dict) -> pd.DataFrame:
    """Pases y posesión de cada equipo en cada partido (resumen de ESPN), en el formato que pide el comparador de equipos.
    Un 0 pases es que ESPN no los da, no un dato."""
    filas = []
    for x in M[M.played].itertuples():
        est = (Rs.get(x.match_id) or {}).get("est") or {}
        for s, t in (("h", x.home), ("a", x.away)):
            e_ = est.get(s) or {}
            pa = pd.to_numeric(e_.get("totalPasses"), errors="coerce")
            po = pd.to_numeric(e_.get("possessionPct"), errors="coerce")
            filas.append((x.season, t, po if po and po == po else np.nan, pa if pa and pa == pa else np.nan))
    return pd.DataFrame(filas, columns=["season", "team", "posesion", "pases"])


def build() -> str:
    from . import report as R
    from . import temporada_extra as TX
    from . import fichas_extra as FX
    from . import navegacion as NAV
    from . import equipos as EQ
    from . import equipos_cifras as ECC
    from . import tema, ligaf_videos, diferido
    _LFCR.clear()
    try:
        _LFCR.update(json.loads((LF.DIR / "crests.json").read_text()))
    except Exception:
        pass
    crests.reset_used()
    M, Rs = cargar()
    ps = player_stats(M, Rs)
    PIDS.clear()
    PIDS.update({r.player: r.player_id for r in ps.itertuples()})
    gl = [{"match_id": mid, "minuto": g["min"], "side": "home" if g["s"] == "h" else "away"}
          for mid, x in Rs.items() if x.get("ok") for g in x["goles"]]
    goles = pd.DataFrame(gl, columns=["match_id", "minuto", "side"])
    cur = M[M.season == SEASON]
    sids = {mid: _sid(mid) for mid in cur.match_id}
    vids = ligaf_videos.load().get("partidos", {})
    now = pd.Timestamp.now(tz=TZ).tz_localize(None)
    pend = cur[~cur.played & (cur.date >= now - pd.Timedelta(hours=3))]
    md_def = int(pend.matchday.min()) if len(pend) else int(cur[cur.played].matchday.max())
    tab = _tabla(M)
    sim = simular(M)
    temp_n = "Liga F · 2026-27"
    with _como_ligaf(M, ps, goles, sids) as R:
        # Jornada
        nav, blocks = jornada_view(R, M, Rs, md_def)
        _guarda_portada(APUESTA.get("md"), portada_datos(M, ps, md_def))
        LC = R.liga_cifras(M)
        c_j = []
        if LC.get("lider"):
            c_j.append((f"{LC['lider'][1]}<small>pts</small>", f"{LC['lider'][0]}, líder",
                        f"<a class='vst-a' href='#{crests.tslug(LC['lider'][0])}'>{e(_corto(LC['lider'][0]))}</a>, líder"))
        if LC.get("pichichi"):
            _pi, _em = LC["pichichi"], LC.get("pichichi_emp", 0)
            cola = "máxima goleadora" if not _em else ("empatada arriba con otra" if _em == 1 else f"empatada arriba con {_em} más")
            c_j.append((f"{_pi[1]}<small>goles</small>", f"{_pi[0]}, {cola}", f"<a class='pl vst-a' href='#j/{_pi[2]}'>{e(_pi[0])}</a>, {cola}"))
        c_j.append((f"{LC['jugados']}<small>/{LC['total']}</small>", "partidos jugados"))
        st_jornada = R.vstage(temp_n, f"Jornada <b>{md_def}</b>", c_j, extra=nav, tid="jtitle", cls="vst-jor")
        lado = _ley_lf(R.standings_html(M)) + R.leaders_html(M)
        # Temporada
        c_t = []
        if not sim.empty:
            pv = lambda v: ("&gt;99" if v >= 0.995 else ("&lt;1" if v < 0.005 else f"{100 * v:.0f}")) + "<small>%</small>"
            S_ = sim.sort_values("campeon", ascending=False)
            c_t.append((pv(S_.campeon.iloc[0]), f"{_corto(S_.equipo.iloc[0])}, campeona"))
            if S_.campeon.iloc[1] >= 0.005:
                c_t.append((pv(S_.campeon.iloc[1]), f"{_corto(S_.equipo.iloc[1])}, campeona"))
            D_ = sim.sort_values("descenso", ascending=False)
            c_t.append((pv(D_.descenso.iloc[0]), f"{_corto(D_.equipo.iloc[0])}, descenso"))
        temporada = _cambia(R.temporada_html(M, sim, ligaf=True), LIGAF_TEMP, "Temporada", tuple(a for a, _ in LIGAF_TEMP))
        temporada = _lineas_temporada(_ley_lf(temporada), M, tab)
        st_temp = R.vstage(temp_n, "La <b>temporada</b>", c_t)
        # Estadísticas
        st_est = R.vstage(temp_n, "Las <b>estadísticas</b>", R.est_cifras(M), wide=True)
        est = _cambia(R.estadisticas_html(M), FEMENINO_EST, "Estadísticas", _EST_AVISA)   # «Equipos en cifras» sale con lo que haya (sin xG ni centros: no hay dato)
        est = _estadisticas_orden(est)
        # Equipos
        usadas = int(ps[ps.minutes > 0].player_id.nunique()) if len(ps) else 0
        at = max(tab, key=lambda t: tab[t][3])
        st_eq = R.vstage(temp_n, "Los <b>equipos</b>", [(str(len(tab)), "equipos en la liga"), (str(usadas), "jugadoras han jugado esta temporada"),
                                                           (f"{tab[at][3]}<small>goles</small>", f"{_corto(at)}, mejor ataque")])
        orden = sorted(tab, key=lambda t: tab[t][0])
        # 21/12/2026: como Primera y Segunda, «Ir a un equipo» (la rejilla de escudos del móvil) arriba y «Comparar dos equipos» debajo
        salto = "".join(f"<a href='#{crests.tslug(t)}'>{_img(t, 30)}<span>{e(_corto(t))}</span></a>" for t in orden)
        tarjetas = (f"<nav class='tm-salto' aria-label='Ir a un equipo'><span class='tm-sh'>Ir a un equipo</span><div class='tm-sg'>{salto}</div></nav>"
                    "<div class='tm-grid'>" + "".join(tarjeta(M, t, tab) for t in orden) + "</div>")
        try:
            from . import equipo_extra as _EE
            tarjetas += _EE.comparador_html(M[M.season == SEASON], _pases(M, Rs), historial=M, en="en la Liga F", ligaf=True) + _EE.recursos()
        except Exception as ex_:
            print(f"[aviso] comparar dos equipos de Liga F: {ex_}")
        _AF.clear()
        from . import afavor as _afv
        equipos = _afv.recursos() + "".join(team_page(R, M, t, tab, ps) for t in orden)
        franja, linea = sigue_html(M, tab)
        # fichas de partido
        fichas = "".join(ficha(R, M, x, Rs, vids) for x in cur.itertuples())
        # buscador
        idx = [[_oficial(t), "Equipo", crests.tslug(t), hashlib.md5(t.encode()).hexdigest()[:8], f"{_oficial(t)} {t} {_corto(t)}",
                {"p": tab[t][0], "pt": tab[t][1], "f": "".join(_res(x, t)[2] for x in cur[cur.played & ((cur.home == t) | (cur.away == t))].iloc[::-1].head(5).itertuples())}]
               for t in orden]
        for t in orden:
            q = cur[(cur.home == t) | (cur.away == t)]
            for y in list(q[~q.played].head(1).itertuples()) + list(q[q.played].tail(1).itertuples()):
                det = f"Jugado · {int(y.fthg)}-{int(y.ftag)}" if y.played else f"Partido · {y.date:%d/%m}"
                ent = [f"{_corto(y.home)} – {_corto(y.away)}", det, _sid(y.match_id), hashlib.md5(y.home.encode()).hexdigest()[:8],
                       f"{y.home} {y.away} {_corto(y.home)} {_corto(y.away)} {_oficial(y.home)} {_oficial(y.away)}"]
                if ent not in idx:
                    idx.append(ent)
        J = jugadoras_data(M, ps)
        for pid, j in sorted(J.items(), key=lambda kv: kv[1]["n"]):
            g_ = sum(x[9] for x in j["p"]); a_ = sum(x[10] for x in j["p"]); mn = sum(x[7] for x in j["p"])
            sv = sum(max(x[13], 0) for x in j["p"]) if j["l"] == "POR" else 0
            pv_ = {k: v for k, v in (("gol", g_), ("asi", a_), ("min", mn), ("sv", sv)) if v}
            idx.append([j["n"], f"Jugadora · {_corto(j['t'])}", f"j/{pid}", hashlib.md5(j["t"].encode()).hexdigest()[:8], "", pv_])
        eqd = {t: [hashlib.md5(t.encode()).hexdigest()[:8], _corto(t), _color(t), crests.tslug(t), nombres.al(t)] for t in tab}
        for t in tab:
            _img(t, 22)
        busca = (f"<script>window.LAB_BUSCA = {json.dumps(idx, ensure_ascii=False, separators=(',', ':'))};"
                 f"window.LF_J = {json.dumps(J, ensure_ascii=False, separators=(',', ':'))};"
                 f"window.LF_EQ = {json.dumps(eqd, ensure_ascii=False, separators=(',', ':'))};</script>")
        busca_js = (R.BUSCA_JS.replace('x[2].slice(0, 2) === "p-"', '(x[2].slice(0, 2) === "p-" || x[2].slice(0, 2) === "f-")')
                    .replace('j: "Jugadores"', 'j: "Jugadoras"')
                    .replace("No hay ningún equipo, partido, jugador, entrenador ni árbitro con ese nombre.", "No hay ningún equipo, partido ni jugadora con ese nombre."))
        busca_js = busca_js.replace('placeholder="Equipo, partido, jugador…"', "")
        js_nav = R.JS.split("</script>", 1)[0] + "</script>"      # el enrutado de Primera: pestañas, fichas y «Volver»
        appbar = R.appbar_html("f", '<a href="#v-jornada" data-view="jornada">Jornada</a><a href="#v-temporada" data-view="temporada">Temporada</a>'
                               '<a href="#v-estadisticas" data-view="estadisticas">Estadísticas</a><a href="#v-equipos" data-view="equipos">Equipos</a>', buscar=True)
        appbar = appbar.replace('placeholder="Equipo, partido, jugador…"', 'placeholder="Equipo, partido o jugadora"').replace(
            'aria-label="Buscar equipo, jugador o entrenador"', 'aria-label="Buscar equipo, partido o jugadora"')
        pildora = re.sub(r"<a href='#v-apuestas'.*?</a>", "", NAV.pildora_html(), flags=re.S)
        pildora = re.sub(r"<!--INT-->.*?<!--/INT-->", "", pildora, flags=re.S)
        foot = R.site_footer("Fuentes: ESPN (calendario, resultados, clasificación, escudos, goleadoras y cifras de cada partido). "
                             "Resúmenes en vídeo: canal oficial de Liga F en YouTube. Probabilidades: cálculo propio.")
        page = f"""<meta charset="utf-8"><title>Liga F · Al Segundo Palo</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Roboto+Condensed:wght@500;700&display=swap">
<style>{R.CSS}{EQ.CSS}{NAV.CSS}{NAV.CSS_PILDORA}{TX.CSS}{ECC.CSS}{FX.CSS}{CSS_LF}{CSS_PARON}
.stand td.tn a {{ display: inline-flex; gap: 6px; align-items: center; color: inherit; text-decoration: none; }}
.fh-n {{ color: inherit; text-decoration: none; }}</style>
{appbar}
<div class="wrap" id="contenido" role="main" tabindex="-1">
<div id="inicio">
{franja}
<div class="view" data-view="jornada">
  {st_jornada}
  <div class="jgrid"><div class="jmain">
  <section id="jornadas">{blocks}</section>
  </div>
  <aside class="jside">{lado}</aside></div><style>{columnas.CSS}</style><script>{columnas.JS}</script>
</div>
<div class="view" data-view="temporada" hidden>
  {st_temp}
  {temporada}
</div>
<div class="view" data-view="estadisticas" hidden>
  {st_est}
  {est}
</div>
<div class="view" data-view="equipos" hidden>
  {st_eq}
  {linea}{tarjetas}
</div>
</div>
{fichas}
{equipos}
<section class="detail" id="jugador-ver" hidden></section>
{foot}
</div>
{busca}{R.JORNADAS_JS}<script>window.LAB_URL = {_web.lab_url_js("f")};</script>
{JUG_JS}{js_nav}{busca_js}{TX.JS}{ECC.JS}{FX.JS}{NAV.JS}{pildora}{NAV.JS_PILDORA}"""
        page = R.es_texto(R.es_decimals(page), flechas=False)
        page = _cambia(page, FEMENINO_TODO)   # 18/12/2026: textos comunes con Primera que aquí van en femenino
        page = _posiciones_fem(page)
        page = crests.with_crests(page)
    from . import fotos
    page = fotos.solo_usadas(page)
    page = tema.aplicar(page)
    page = diferido.diferir(page)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(page, encoding="utf-8")
    from . import tacto
    tacto.copiar(OUT.parent, diferido.deshacer(page), ligaf=True)
    n_g = sum(1 for x in Rs.values() if x.get("ok"))
    print(f"[liga F] panel: {len(cur)} fichas de partido, {len(tab)} equipos, {len(J)} jugadoras; "
          f"{n_g} partidos con goleadoras y {sum(1 for k in cur.match_id if k in vids)} con vídeo")
    return str(OUT)
