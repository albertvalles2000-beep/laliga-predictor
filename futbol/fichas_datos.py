"""Tres bloques con datos que ya teníamos y no enseñábamos (19/12/2026, aprobados a partir de bocetos).

Todo lo de este módulo es nuevo y no toca `jugadores.py`, `equipos.py`, `fichas_extra.py` ni `report.py`: se conecta con unas
pocas líneas (ver CONEXIÓN). El del boceto 4, «Goles por tramo de minuto», se descartó y no está.

  1. «Cómo le llegan los goles»  (ficha de jugador, solo Primera). Sale de `pbp_shots`. Solo con tres goles o más.
     Frase llana arriba, «De qué tipo son» (cada fila: «3 de 13» y debajo «en la liga, el 9 %»; la barra es su porcentaje y la
     media de la liga, una marca con leyenda), «Su socio» en azul marino, «Con qué remata» y «Los goles, uno a uno» plegado,
     con cada fila llevando al partido. Va justo después del mapa de tiros (o de «Cómo marca»).
  2. «Lesiones y bajas»  (ficha de jugador, Primera y Segunda). Sale de `data/[segunda/]bajas_hist.jsonl` (`bajas.hist_load()`).
     Línea resumen, una tarjeta por baja (la más reciente arriba) con fechas, días, motivo (si lo hay), «Vuelta prevista» y los
     partidos que se perdió como fichas con escudo y resultado, y una tira fina de la temporada por meses. Va antes de
     «De dónde viene». Solo sale si el jugador tiene alguna baja apuntada.
  3. «Por dónde ataca»  (ficha de equipo, solo Primera). Sale de `pbp_shots` (x, y). Campo visto desde arriba con los tiros y
     los goles, y el reparto por carril (izquierda, centro, derecha) frente a la media de la liga. Va debajo de
     «A favor y en contra». Es HTML ya montado (la ficha de equipo se compila en Python): no usa JSON ni JS.

API
  goles_jugadores(out, db_path, season)                  -> int   añade out[pid]["fdg"]
  bajas_jugadores(out, db_path, season, hist_path=None)  -> int   añade out[pid]["fdb"]
  equipo_html(team, db_path, season)                     -> str   la sección «Por dónde ataca» (vacía si no hay datos)
  recursos()                                             -> str   <style> con las clases «fd-» de los tres bloques
  JS                                                     -> str   <script> que define window.LabFd.jugador(id, J, host)

Claves nuevas del JSON de jugadores (`reports[/segunda]/jugadores/<temporada>.json`, dentro de cada jugador de «j»):
  fdg  {"g": [[jornada, partido, cid_rival, rival, minuto, tipo, cuerpo, pasador, id_pasador], …],
        "l": [goles_de_la_liga, [por tipo], [por cuerpo]]}
       tipo: 0 pase, 1 pase en profundidad, 2 centro, 3 balón parado, 4 contraataque, 5 sin pase, 6 penalti
       cuerpo: 0 pie izquierdo, 1 pie derecho, 2 cabeza, 3 otra
  fdb  {"i": "AAAA-MM-DD" (desde cuándo hay bajas apuntadas),
        "e": [{"d": desde, "h": hasta o 0 si sigue, "v": vuelta prevista o "", "m": motivo o "",
               "p": [[fecha, partido, cid_rival, rival, goles_suyos, goles_rival, casa 1/0], …] (los jugados durante la baja),
               "q": partidos que le quedan por jugar a su equipo hasta la vuelta prevista (solo si hay)}, …]}

CONEXIÓN (lo que hay que añadir; lo hará quien tenga ahora esos ficheros)

  futbol/jugadores.py
    a) en `build()`, justo después del bloque `try: … fichas_extra.jugadores_extra(out, LIGAS[liga_actual], season) …`:

        try:   # tres bloques con datos que no enseñábamos (fichas_datos.py, 19/12/2026)
            from . import fichas_datos as _fd
            _fd.goles_jugadores(out, LIGAS[liga_actual], season)      # solo hay datos en Primera; en Segunda no añade nada
            _fd.bajas_jugadores(out, LIGAS[liga_actual], season, config.ROOT / "data" / ("segunda" if liga_actual == "Segunda" else "") / "bajas_hist.jsonl")
        except Exception as ex:
            print(f"[aviso] fichas de jugador, goles y bajas: {ex}")

       (con la carpeta vacía, `Path / "" / "x"` es simplemente `data/x`: vale tal cual.)
    b) en `VISOR_JS`, justo debajo de la línea `if (window.LabFx) window.LabFx.jugador(id, J, host, cargar);`:

        if (window.LabFd) window.LabFd.jugador(id, J, host);   // cómo le llegan los goles y lesiones (fichas_datos.py)

       y en el mapa `CORTO` del menú de apartados, dos entradas más: `"Cómo le llegan los goles": "Goles", "Lesiones y bajas": "Bajas"`.
    c) al final del fichero, debajo de la definición de `VISOR_JS`:

        from . import fichas_datos as _fdj
        VISOR_JS += _fdj.JS

  futbol/equipos.py
    d) donde está `pages = [_af.recursos()]`, los estilos de los tres bloques, una sola vez (valen también para las fichas de
       jugador: van en el mismo panel):

        from . import fichas_datos as _fd
        pages = [_af.recursos(), _fd.recursos()]       # y en el `except`, `pages = [_fd.recursos()]`

    e) en `team_page()`, justo debajo del bloque «A favor y en contra» (el `try` que acaba en `print(f"[aviso] a favor y en contra de {team}: {ex}")`):

        try:      # «Por dónde ataca» (fichas_datos.py, 19/12/2026): solo Primera, donde hay posición de cada tiro
            from . import fichas_datos as _fd
            pd_ = _fd.equipo_html(team, config.DB_PATH, season)
            if pd_:
                out.append(pd_)
        except Exception as ex:
            print(f"[aviso] por dónde ataca {team}: {ex}")

       (`equipo_html` devuelve la sección completa, `<section class='axc fd-sec fd-pa'>…`. En Segunda devuelve "" porque
       `pbp_shots` no trae posición, así que no hace falta preguntar por la liga. «Por dónde ataca» no lleva clave en el JSON.)

Reglas de la casa: aspecto «Pizarra» (blanco con sombra, Anton azul marino, etiquetas en Roboto Condensed), texto justificado, del
uno al nueve en letra, iconos dibujados, nombres de jugador pulsables, animaciones con `backwards` y `prefers-reduced-motion`.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import html
import json
import re
import sqlite3
import unicodedata
from pathlib import Path

import pandas as pd

from . import nombres as N

e = html.escape

# ----------------------------------------------------------------------------------------------- utilidades
_PAL = {0: "cero", 1: "un", 2: "dos", 3: "tres", 4: "cuatro", 5: "cinco", 6: "seis", 7: "siete", 8: "ocho", 9: "nueve"}
PCT = "\u202f%"      # el espacio fino y el porcentaje, como en el resto de la web


def _w(n: int, uno: str = "un") -> str:
    """Del uno al nueve, en letra; del diez en adelante, en cifras."""
    return uno if n == 1 else _PAL.get(n, str(n))


def _mil(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def _cid(team: str) -> str:
    """Clase del escudo en el panel (la misma que pone crests.img)."""
    return hashlib.md5(team.encode()).hexdigest()[:8]


def _q(sql: str, params, db_path) -> pd.DataFrame:
    with sqlite3.connect(str(db_path)) as con:
        return pd.read_sql(sql, con, params=params)


def _plano(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", str(s)) if not unicodedata.combining(c)).lower().strip()


def _ids(ps: pd.DataFrame) -> dict:
    """{(equipo, nombre): id} y {("", nombre): id} para los nombres que solo tiene un jugador."""
    ids = {(t, n): p for t, n, p in zip(ps.team, ps.player, ps.pid)}
    uno = ps.groupby("player").pid.nunique()
    ids.update({("", n): ps[ps.player == n].pid.iloc[0] for n in uno[uno == 1].index})
    return ids


def _busca(ids: dict, plantel: dict, eq, nombre):
    """El id del jugador de una baja, que se escribe a mano: por su nombre, por uno más largo o más corto o por el apellido."""
    p = ids.get((eq, nombre)) or plantel.get(eq, {}).get(_plano(nombre))
    if p:
        return p
    from .convocatoria import mismo          # nombre más largo o más corto («Pablo Gavián Alonso»), si es uno solo
    c = {pid for nn, pid in plantel.get(eq, {}).items() if mismo(nombre, nn)}
    if len(c) == 1:
        return c.pop()
    ap = _plano(nombre).split()[-1:]       # si solo cuadra el apellido y es el único así en ese equipo, vale
    c = [pid for nn, pid in plantel.get(eq, {}).items() if ap and nn.split()[-1:] == ap]
    return c[0] if len(c) == 1 else None


def _plantilla(season: str, db_path, jugados: set) -> pd.DataFrame:
    ps = _q("SELECT player, player_id, team, match_id FROM player_stats WHERE match_id LIKE ?", (f"{season}%",), db_path)
    ps = ps[ps.match_id.isin(jugados)].copy()
    ps["pid"] = ps.player_id.astype(str)
    return ps


# ----------------------------------------------------------------------------------------------- 1 · cómo le llegan los goles
# El tipo de gol sale de cómo se jugó y de la asistencia que da la narración. Penalti, córner, balón parado y contraataque salen
# SOLO de la jugada (`situacion`), con las mismas categorías y nombres que los filtros «Jugada» del mapa de tiros
# (mapa_tiros.SI: En jugada, Contra, Córner, Balón parado, Penalti), para que las cifras cuadren entre los dos bloques (19/12/2026).
# El resto de los goles «en jugada» se reparte por el tipo de pase.
TIPO_PASE, TIPO_PROF, TIPO_CENTRO, TIPO_BP, TIPO_CONTRA, TIPO_SIN, TIPO_PEN, TIPO_COR = range(8)
NTIPOS = 8
CUERPOS = ["izquierda", "derecha", "cabeza"]
MIN_GOLES = 3


def _tipo(asis, sit) -> int:
    if sit == "penalti":
        return TIPO_PEN
    if sit == "corner":
        return TIPO_COR
    if sit == "balon_parado":
        return TIPO_BP
    if sit == "contraataque":
        return TIPO_CONTRA
    if asis == "centro":
        return TIPO_CENTRO
    if asis == "pase_filtrado":
        return TIPO_PROF
    if asis in ("pase", "pase_cabeza"):
        return TIPO_PASE
    return TIPO_SIN


def _minuto(m: float) -> int:
    """Como en el resto de las fichas: el minuto en el que cae el gol (el añadido va en el 90)."""
    return int(m) + 1 if m < 90 else 90


def goles_jugadores(out: dict, db_path, season: str) -> int:
    """Añade a cada jugador con tres goles o más en `pbp_shots` la clave «fdg» (ver el docstring del módulo).
    Devuelve cuántos jugadores la llevan. Sin narración jugada a jugada (Segunda) no hace nada."""
    sh = _q("SELECT match_id, team, rival, jugador, asistente, minuto, x, cuerpo, situacion, asistencia, resultado FROM pbp_shots "
            "WHERE season=?", (season,), db_path)
    if sh.empty or sh.x.notna().mean() <= 0.9:      # en Segunda solo están los goles, sin posición ni asistencia: no hay bloque
        return 0
    g = sh[sh.resultado == "gol"].copy()
    if g.empty:
        return 0
    g["tipo"] = [_tipo(a, s) for a, s in zip(g.asistencia, g.situacion)]
    g["cu"] = g.cuerpo.map({c: i for i, c in enumerate(CUERPOS)}).fillna(3).astype(int)
    liga = [int(len(g)), [int((g.tipo == i).sum()) for i in range(NTIPOS)], [int((g.cu == i).sum()) for i in range(4)]]
    m = _q("SELECT match_id, date, matchday FROM matches WHERE season=? AND played=1", (season,), db_path)
    jor, fec = dict(zip(m.match_id, m.matchday)), dict(zip(m.match_id, m.date))
    ps = _plantilla(season, db_path, set(m.match_id))
    ids = _ids(ps)
    n = 0
    g["pid"] = [ids.get((t, j)) or ids.get(("", j)) for t, j in zip(g.team, g.jugador)]
    g = g[g.pid.notna() & g.pid.isin(list(out))]          # un jugador que cambió de equipo junta los goles de todos
    for pid, x in g.groupby("pid"):
        if len(x) < MIN_GOLES:
            continue
        x = x.assign(jor_=x.match_id.map(lambda k: int(jor.get(k) or 0)), fec_=x.match_id.map(lambda k: str(fec.get(k) or "")))
        x = x.sort_values(["fec_", "minuto"])
        filas = []
        for r in x.itertuples():
            pas = r.asistente if isinstance(r.asistente, str) and r.asistente else ""
            filas.append([r.jor_, r.match_id, _cid(r.rival), N.corto(r.rival), _minuto(float(r.minuto)), int(r.tipo), int(r.cu),
                          pas, (ids.get((r.team, pas)) or ids.get(("", pas)) or "") if pas else ""])
        out[pid]["fdg"] = {"g": filas, "l": liga}
        n += 1
    return n


# ----------------------------------------------------------------------------------------------- 2 · lesiones y bajas
def _fecha(s) -> _dt.date | None:
    try:
        return _dt.date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def _tramos(hist: list[dict]) -> dict:
    """{(equipo, jugador): [{"d", "h", "v", "m"}…]} con una baja por tramo seguido.

    Cada baja del historial es un «desde» (la fecha de su alta) con su alta, sus cambios (motivo o vuelta prevista) y, si ya
    acabó, su fin; la fecha de fin es la del evento. Las que se apuntan una detrás de otra (la siguiente empieza como mucho un
    día después de que acabe la anterior: se vuelven a dar de alta tras cada partido) son una sola. `h` = 0 si sigue."""
    por: dict = {}
    for r in sorted(hist, key=lambda r: r.get("t") or ""):
        k = (r.get("equipo"), r.get("jugador"), r.get("desde"))
        if not (k[0] and k[1] and _fecha(k[2])):
            continue
        b = por.setdefault(k, {"d": str(k[2])[:10], "h": 0, "v": "", "m": ""})
        if r.get("motivo"):
            b["m"] = str(r["motivo"]).strip()
        if r.get("hasta"):
            b["v"] = str(r["hasta"])[:10]
        if r.get("evento") == "fin":
            b["h"] = str(r.get("t") or "")[:10]
        elif b["h"]:
            b["h"] = 0                 # reabierta tras un fin
    res: dict = {}
    for (eq, ju, _d), b in por.items():
        res.setdefault((eq, ju), []).append(b)
    for k, xs in res.items():
        xs.sort(key=lambda b: b["d"])
        juntas: list = []
        for b in xs:
            ant = juntas[-1] if juntas else None
            if ant and (not ant["h"] or (_fecha(b["d"]) - _fecha(ant["h"])).days <= 1):
                ant["h"], ant["m"], ant["v"] = b["h"], b["m"] or ant["m"], b["v"]     # manda lo último apuntado
            else:
                juntas.append(dict(b))
        res[k] = juntas
    return res


def _registro(hist_path) -> list:
    """El `bajas.json` que va junto a ese historial (el registro manda en la vuelta prevista, como en `report.baja_vuelta`)."""
    try:
        with open(Path(hist_path).with_name("bajas.json"), encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return []


def _vuelta(equipo: str, jugador: str, hasta: str, motivo: str, reg: list, hoy: _dt.date) -> dict:
    """La vuelta prevista de una baja abierta, como la enseñan la ficha de equipo y la del partido."""
    from . import bajas as BJ
    for x in reg:
        if x.get("jugador") == jugador and x.get("equipo") == equipo:
            hasta, motivo = x.get("hasta") or hasta, x.get("motivo") or motivo
    if hasta and _fecha(hasta) and _fecha(hasta) < hoy:
        return {}
    return BJ.vuelta(hasta, motivo)


def bajas_jugadores(out: dict, db_path, season: str, hist_path=None, hist: list[dict] | None = None, hoy: str | None = None) -> int:
    """Añade a cada jugador con alguna baja apuntada la clave «fdb» (ver el docstring del módulo). `hist_path`: el
    `bajas_hist.jsonl` de la liga (sin él, `bajas.hist_load()`); `hist`: las líneas ya leídas. Devuelve cuántos la llevan."""
    if hist is None:
        if hist_path is not None:
            try:
                with open(hist_path, encoding="utf-8") as f:
                    hist = [json.loads(l) for l in f.read().splitlines() if l.strip()]
            except FileNotFoundError:
                hist = []
        else:
            from . import bajas as _bj
            hist = _bj.hist_load()
    if not hist:
        return 0
    hoy_d = _fecha(hoy) if hoy else _dt.date.today()
    from . import bajas as _bjr
    reg = _bjr.load() if hist_path is None else _registro(hist_path)
    desde_hist = min((str(h["desde"])[:10] for h in hist if h.get("desde")), default="")
    tram = _tramos(hist)
    allm = _q("SELECT match_id, date, home, away, played, fthg, ftag FROM matches WHERE season=?", (season,), db_path)
    ps = _plantilla(season, db_path, set(allm[allm.played == 1].match_id))
    ids = _ids(ps)
    plantel: dict = {}      # equipo -> {nombre sin tildes: id}: los nombres de las bajas se escriben a mano
    for t, nn, p in zip(ps.team, ps.player, ps.pid):
        plantel.setdefault(t, {})[_plano(nn)] = p

    busca = lambda eq, nombre: _busca(ids, plantel, eq, nombre)

    mins = _q("SELECT match_id, team, player_id, minutes FROM player_stats WHERE match_id LIKE ?", (f"{season}%",), db_path)
    mins = mins[mins.minutes.fillna(0) > 0]
    jug: dict = {}          # (equipo, id) -> partidos en los que jugó
    for t_, i_, m_ in zip(mins.team, mins.player_id.astype(str), mins.match_id):
        jug.setdefault((t_, i_), set()).add(m_)
    n = 0
    for (eq, ju), eps in tram.items():
        pid = busca(eq, ju)
        if not pid or pid not in out:
            continue
        ms = allm[(allm.home == eq) | (allm.away == eq)].sort_values("date")
        mios = jug.get((eq, str(pid)), set())
        lista = []
        previo = None       # el fin del tramo anterior
        for b in eps:
            d0 = _fecha(b["d"])
            fin = _fecha(b["h"]) if b["h"] else hoy_d
            # La baja se apunta cuando alguien la da, no cuando empieza (Guruzeta: apuntada el 7/12, sin jugar desde el 17/10):
            # los partidos perdidos se cuentan desde el último en que jugó, si es un jugador que contaba (jugó al menos un tercio
            # de los de su equipo hasta entonces) y no se mete en el tramo anterior (20/12/2026)
            u = None
            jug_ant = [(_fecha(r.date), r.match_id) for r in ms.itertuples() if r.played == 1 and _fecha(r.date) and _fecha(r.date) < d0]
            ult = [f for f, mid in jug_ant if mid in mios]
            if ult:
                ua = max(ult)
                hasta_u = [1 for f, mid in jug_ant if f <= ua]
                jugo = [1 for f, mid in jug_ant if f <= ua and mid in mios]
                if len(jugo) * 3 >= len(hasta_u) and (previo is None or ua >= previo) and any(f > ua for f, _ in jug_ant):
                    u = ua
            p, q = [], 0
            for r in ms.itertuples():
                f = _fecha(r.date)
                if f is None or f < d0 and not (u and f > u):
                    continue
                if r.match_id in mios:
                    continue         # un partido en el que jugó no se cuenta como perdido
                casa = r.home == eq
                riv = r.away if casa else r.home
                if r.played == 1 and f <= fin:
                    gf, gc = (r.fthg, r.ftag) if casa else (r.ftag, r.fthg)
                    p.append([str(r.date)[:10], r.match_id, _cid(riv), N.corto(riv), int(gf), int(gc), int(casa)])
                elif r.played != 1 and not b["h"] and b["v"] and f <= _fecha(b["v"]):
                    q += 1
            v = b["v"] if (not b["h"] and b["v"] and _fecha(b["v"]) >= hoy_d) else ""
            vt = _vuelta(eq, ju, b["v"], b["m"], reg, hoy_d) if not b["h"] else {}
            previo = fin
            lista.append({"d": b["d"], "h": b["h"] or 0, "v": v, **({"vt": vt} if vt else {}), "m": b["m"], "p": p, **({"q": q} if q else {}), **({"u": str(u)} if u else {})})
        out[pid]["fdb"] = {"i": desde_hist, "e": lista}
        n += 1
    return n


def estados_jugadores(out: dict, db_path, season: str) -> int:
    """Añade «st» a los jugadores que están ahora lesionados, de baja o sancionados (C24, 20/12/2026), con lo que ya apuntamos:
    las bajas de `data/[segunda/]bajas.json` que siguen vigentes y los sancionados del próximo partido (`sanciones.status`).
    st = {"k": "les" | "baj" | "san", "v": vuelta prevista o "", "m": motivo, "s": «por roja» o «por amarillas» si es sanción}.
    Una lesión manda sobre una sanción, como en los iconos de las listas (`report.estados_css`)."""
    from . import bajas as BJ, sanciones
    allm = _q("SELECT match_id FROM matches WHERE season=? AND played=1", (season,), db_path)
    ps = _plantilla(season, db_path, set(allm.match_id))
    ids = _ids(ps)
    plantel: dict = {}
    for t, nn, p in zip(ps.team, ps.player, ps.pid):
        plantel.setdefault(t, {})[_plano(nn)] = p

    busca = lambda eq, nombre: _busca(ids, plantel, eq, nombre)

    hoy = pd.Timestamp.now().normalize()
    n = 0
    from . import fichajes
    for b in fichajes.sin_idos(BJ.load()):
        if not BJ.sigue(b, hoy):
            continue
        pid = busca(b.get("equipo"), b.get("jugador") or "")
        if not pid or pid not in out:
            continue
        mot = str(b.get("motivo") or "")
        if re.search(r"sanci|roja|amarilla", mot.lower()):
            hv = str(b.get("hasta") or "")[:10]     # la vuelta, la misma que en la ficha de equipo y en la del partido
            vt = BJ.vuelta(hv, mot)
            out[pid]["st"] = {"k": "san", "v": "", "m": mot, "s": "por roja" if "roja" in mot.lower() else "por amarillas" if "amarilla" in mot.lower() else "",
                              **({"vt": vt, "hv": hv} if vt else {})}
        else:
            les = re.search(r"lesi|rotur|fractur|esguinc|distens|sobrecarg|contractur|ligament|menisc|tend[ií]|muscul|gemelo|rodilla|tobillo|pubalgia|cirug|operad|edema|elongac|hombro|isquio|aductor|cu[aá]driceps|fisura|luxaci", mot.lower())
            vt = BJ.vuelta(str(b.get("hasta") or "")[:10], mot)
            out[pid]["st"] = {"k": "les" if les else "baj", "v": str(b.get("hasta") or "")[:10], "m": mot, **({"vt": vt} if vt else {})}
        n += 1
    try:
        st = sanciones.status()
    except Exception:
        st = {}
    for t, d in st.items():
        for w in d.get("sancionados", []):
            pid = busca(t, w["jugador"])
            if pid and pid in out and "st" not in out[pid]:
                roja = "roja" in str(w.get("motivo", "")).lower()
                out[pid]["st"] = {"k": "san", "v": "", "m": str(w.get("motivo", "")), "s": "por roja" if roja else "por amarillas"}
                n += 1
    return n


# ----------------------------------------------------------------------------------------------- 3 · por dónde ataca
def _carril(y: float) -> str:
    """El campo se mira desde la portería rival: y de 60 en adelante es la izquierda de quien ataca (coincide con el campo `lado`
    de la narración) y menos de 40, la derecha. El centro, de 40 a 60."""
    return "der" if y < 40 else ("izq" if y >= 60 else "cen")


CARRILES = [("izq", "Izquierda"), ("cen", "Centro"), ("der", "Derecha")]


def _fila_html(lab: str, k: int, n: int, kl: int, nl: int) -> str:
    me, lg = round(100 * k / n) if n else 0, round(100 * kl / nl) if nl else 0
    return (f"<div class='fd-rw'><div class='fd-lb'><b>{e(lab)}</b></div>"
            f"<div class='fd-bar' role='img' aria-label='{k} de {n}; la media de la liga, el {lg} %'><i class='fd-fill' style='--w:{me}%'></i>"
            f"<i class='fd-mk' style='--x:{lg}%'></i></div>"
            f"<div class='fd-v'><b>{k}</b> de {n}<small>en la liga, el {lg}{PCT}</small></div></div>")


def _campo_svg(dots: list, team: str) -> str:
    """Campo visto desde arriba (la portería rival arriba y la izquierda de quien ataca a la izquierda). Los tiros sin gol van
    en un solo trazo de puntos (pesa poco); los goles, en círculos."""
    def px(y): return round(100 - y, 1)
    def py(x): return round((100 - x) * 1.2, 1)
    a, p, s = (100 - 84.3) * 1.2, (100 - 94.8) * 1.2, (100 - 88.6) * 1.2
    lin = (f"<rect class='fd-l' x='.5' y='.5' width='99' height='59'/><rect class='fd-l' x='20.4' y='.5' width='59.2' height='{a:.1f}'/>"
           f"<rect class='fd-l' x='36.8' y='.5' width='26.4' height='{p:.1f}'/><circle class='fd-l' cx='50' cy='{s:.1f}' r='.5'/>"
           f"<path class='fd-l' d='M41 {a:.1f} A9 9 0 0 0 59 {a:.1f}'/><path class='fd-l' d='M38 60 A12 12 0 0 1 62 60'/>")
    carril = ("<rect class='fd-cz' x='0' y='0' width='40' height='60'/><rect class='fd-cz' x='60' y='0' width='40' height='60'/>"
              "<path class='fd-cl' d='M40 0V60M60 0V60'/>")
    D = [d for d in dots if d[0] >= 50]
    sueltos = "".join(f"M{px(y)} {py(x)}h.01" for x, y, g in D if not g)
    goles = "".join(f"<circle class='fd-g' style='--i:{i}' cx='{px(y)}' cy='{py(x)}' r='2.1'/>" for i, (x, y, g) in enumerate(d for d in D if d[2]))
    return (f"<svg class='fd-cv' viewBox='0 0 100 60' role='img' aria-label='Campo visto desde arriba con los {len(dots)} tiros {e(N.del_(team))}'>"
            f"<rect class='fd-pasto' width='100' height='60'/>{carril}{lin}<path class='fd-t' d='{sueltos}'/>{goles}</svg>")


def _puntos(n: int) -> str:
    return f"{_w(n)} {'punto' if n == 1 else 'puntos'}"


def _frase_carriles(nombre: str, mi: dict, lg: dict) -> str:
    """Dos frases como mucho: el carril donde tira más que la media y el que menos. Si ninguno se aparta cuatro puntos, lo dice."""
    dif = {k: mi[k] - lg[k] for k, _ in CARRILES}
    mas, menos = max(dif, key=dif.get), min(dif, key=dif.get)
    por = {"izq": "por la izquierda", "cen": "por el centro", "der": "por la derecha"}
    if dif[mas] < 4 and -dif[menos] < 4:
        return (f"{nombre} reparte sus tiros como el resto de la liga: el {mi['izq']}{PCT} por la izquierda, el {mi['cen']}{PCT} por el "
                f"centro y el {mi['der']}{PCT} por la derecha.")
    f = []
    if dif[mas] >= 4:
        f.append(f"{nombre} tira {por[mas]} el {mi[mas]}{PCT} de las veces, {_puntos(dif[mas])} más que la media de la liga ({lg[mas]}{PCT})")
    if -dif[menos] >= 4:
        if f:
            f.append(f"{por[menos].capitalize()} sale solo el {mi[menos]}{PCT} de sus tiros, {_puntos(-dif[menos])} menos que el resto ({lg[menos]}{PCT})")
        else:
            f.append(f"{nombre} tira {por[menos]} solo el {mi[menos]}{PCT} de las veces, {_puntos(-dif[menos])} menos que la media de la liga ({lg[menos]}{PCT})")
    return ". ".join(f) + "."


def equipo_html(team: str, db_path, season: str) -> str:
    """La sección «Por dónde ataca» de la ficha de equipo, ya montada. Vacía si el equipo tiene menos de 20 tiros con posición
    (Segunda: la narración no trae dónde fue cada tiro)."""
    sh = _q("SELECT team, x, y, resultado FROM pbp_shots WHERE season=? AND x IS NOT NULL AND y IS NOT NULL", (season,), db_path)
    mine = sh[sh.team == team]
    if len(mine) < 20:
        return ""
    n, nl = len(mine), len(sh)
    cm, cl = mine.y.map(_carril), sh.y.map(_carril)
    k = {c: int((cm == c).sum()) for c, _ in CARRILES}
    kl = {c: int((cl == c).sum()) for c, _ in CARRILES}
    mi = {c: round(100 * k[c] / n) for c in k}
    lg = {c: round(100 * kl[c] / nl) for c in kl}
    pj = int(_q("SELECT COUNT(*) n FROM matches WHERE season=? AND played=1 AND (home=? OR away=?)", (season, team, team), db_path).n[0])
    dots = [(float(x), float(y), r == "gol") for x, y, r in zip(mine.x, mine.y, mine.resultado)]
    goles = sum(1 for d in dots if d[2])
    filas = "".join(_fila_html(t, k[c], n, kl[c], nl) for c, t in CARRILES)
    frase = _frase_carriles(N.el(team, True), mi, lg)      # a la vista, sin abrir (C20, 20/12/2026)
    cuerpo = (f"<div class='fd-campo'><div class='fd-cw'><div class='fd-lados'><span>Izquierda</span><span>Derecha</span></div>{_campo_svg(dots, team)}"
              f"<div class='fd-key'><span><i class='fd-k-t'></i>Tiro</span><span><i class='fd-k-g'></i>Gol</span><span><i class='fd-k-c'></i>Carriles de los lados</span></div></div>"
              f"<div class='fd-bl'><h4>Frente a la media de la liga</h4>{filas}"
              f"<p class='fd-leg'><i class='fd-mk-s'></i><span>La marca es la media de la liga: dónde acabaría la barra si tirara como el resto. "
              f"Son {_mil(n)} tiros {e(N.del_(team))} en {_w(pj)} partidos, frente a {_mil(nl)} de toda la liga.</span></p>"
              f"<p class='fd-nota'>El campo se ve desde arriba y desde el punto de vista de quien ataca: la portería rival arriba y su izquierda a la izquierda. "
              f"Cada punto es un tiro y cada círculo, un gol ({goles}). El carril del centro es el pasillo central, más o menos el ancho del área pequeña; "
              f"izquierda y derecha son el resto, hasta la banda. Los tiros desde el propio campo no se dibujan, pero cuentan en el reparto.</p></div></div>")
    from .tema import pleg
    return f"<section class='axc fd-sec fd-pa'><header class='axc-h'><h3>Por dónde ataca</h3></header>{pleg('Ver por dónde ataca', cuerpo, e(frase))}</section>"


# ----------------------------------------------------------------------------------------------- estilos
CSS = """
/* ===== fichas_datos.py: «Cómo le llegan los goles», «Lesiones y bajas» y «Por dónde ataca» (19/12/2026) ===== */
.fd-sec { --fd-navy: var(--navy, #12263a); --fd-amb: var(--ambar, #f0b23e); --fd-amb-l: #fdf0d3; --fd-mut: var(--muted, #5a6673); --fd-line: var(--line, #dfe5ec);
  --fd-cas: #f1f4f8; --fd-t: "Anton", var(--titular, "Roboto Condensed", sans-serif); --fd-e: "Roboto Condensed", var(--display, "Arial Narrow", sans-serif);
  --fd-l: var(--lectura, "IBM Plex Sans", "Libre Franklin", Arial, sans-serif); --fd-b: var(--body, "Libre Franklin", Arial, sans-serif); }
.fd-sec *, .fd-sec *::before, .fd-sec *::after { box-sizing: border-box; }
.fd-sec .fd-txt { margin: 0 0 6px; font: 400 15.5px/1.55 var(--fd-l); color: var(--fg, #14202b); text-align: justify; hyphens: auto; -webkit-hyphens: auto; }
.fd-sec .fd-txt a.pl { font-weight: 700; color: var(--fd-navy); text-decoration: underline; text-decoration-color: var(--fd-amb); text-decoration-thickness: 2px; text-underline-offset: 3px; hyphens: manual; border-radius: 3px; }
.fd-sec .fd-txt a.pl:hover, .fd-sec .fd-txt a.pl:focus-visible { background: var(--fd-amb-l); }
.fd-sec .fd-nota { margin: 10px 0 0; font: 400 12.5px/1.55 var(--fd-l); color: var(--fd-mut); text-align: justify; hyphens: auto; -webkit-hyphens: auto; }
.fd-sec h4 { margin: 0 0 4px; font: 700 12px var(--fd-e); text-transform: uppercase; letter-spacing: .1em; color: var(--fd-navy); }
.fd-g2 { display: grid; grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr); gap: 8px 28px; align-items: start; }
.fd-bl { min-width: 0; }
/* filas: el nombre y su aclaración, la barra con la marca de la liga y la cifra */
.fd-rw { display: grid; grid-template-columns: minmax(0, 190px) minmax(0, 1fr) 118px; gap: 4px 14px; align-items: center; padding: 10px 0; border-bottom: 1px solid var(--fd-line); }
.fd-rw:last-of-type { border-bottom: 0; }
.fd-lb b { display: block; font: 700 13.5px/1.2 var(--fd-b); color: var(--fd-navy); }
.fd-lb small { display: block; margin-top: 2px; font: 400 12px/1.3 var(--fd-l); color: var(--fd-mut); }
.fd-bar { position: relative; height: 14px; background: var(--fd-cas); min-width: 0; }
.fd-fill { position: absolute; left: 0; top: 0; bottom: 0; width: var(--w); background: var(--fd-navy); transform-origin: left; }
.fd-fill.am { background: var(--fd-amb); }
.fd-mk { position: absolute; top: -5px; bottom: -5px; left: var(--x); width: 3px; margin-left: -1.5px; background: #fff; box-shadow: 0 0 0 1.5px var(--fd-navy); z-index: 1; }
.fd-v { text-align: right; font: 400 14px/1.15 var(--fd-b); color: var(--fd-mut); white-space: nowrap; }
.fd-v b { font: 400 24px/1 var(--fd-t); color: var(--fd-navy); margin-right: 2px; }
.fd-v small { display: block; margin-top: 3px; font: 600 11px var(--fd-e); letter-spacing: .04em; color: var(--fd-mut); }
.fd-leg { margin: 12px 0 0; display: flex; gap: 10px; align-items: flex-start; font: 400 12.5px/1.5 var(--fd-l); color: var(--fd-mut); text-align: justify; hyphens: auto; -webkit-hyphens: auto; }
.fd-mk-s { flex: none; width: 3px; height: 15px; margin: 2px 1px 0 2px; background: #fff; box-shadow: 0 0 0 1.5px var(--fd-navy); display: inline-block; }
/* su socio */
.fd-socio { background: var(--fd-navy); color: #fff; padding: 16px 18px 18px; box-shadow: inset 0 -4px 0 var(--fd-amb); margin: 0 0 22px; }
.fd-socio small { font: 700 11px var(--fd-e); text-transform: uppercase; letter-spacing: .12em; color: var(--fd-amb); }
.fd-socio .fd-sn { margin: 6px 0 2px; font: 400 28px/1.08 var(--fd-t); text-transform: uppercase; letter-spacing: .03em; }
.fd-socio a.pl { color: #fff; text-decoration: underline; text-decoration-color: var(--fd-amb); text-decoration-thickness: 2px; text-underline-offset: 4px; border-radius: 3px; }
.fd-socio a.pl:hover, .fd-socio a.pl:focus-visible { background: rgba(255,255,255,.14); }
.fd-socio p { margin: 8px 0 12px; font: 400 14px/1.5 var(--fd-l); color: #dbe5f1; text-align: justify; hyphens: auto; -webkit-hyphens: auto; }
.fd-socio p.fd-otros { margin: 12px 0 0; font-size: 13.5px; }
.fd-socio .fd-otros a.pl { font-weight: 700; text-underline-offset: 3px; }
.fd-socio a.pl[href]::after { content: none !important; display: none !important; }   /* en títulos grandes, sin icono de lesión o apercibido */
.fd-sqs { display: grid; gap: 10px; }
.fd-sqr > span { display: block; margin: 0 0 4px; font: 700 11px var(--fd-e); letter-spacing: .08em; text-transform: uppercase; color: #dbe5f1; }
.fd-sq { display: grid; grid-template-columns: repeat(var(--n, 10), minmax(0, 1fr)); gap: 3px; }
.fd-sq i { display: block; height: 16px; max-width: 22px; background: rgba(255,255,255,.18); }
.fd-sq i.on { background: var(--fd-amb); }
/* desplegable de la casa: botón azul marino con raya y flecha ámbar */
.fd-dd { margin-top: 18px; }
.fd-dd > summary { color: #fff !important; display: inline-flex; align-items: center; gap: 10px; min-height: 44px; padding: 0 16px; background: #12263a; color: #fff; box-shadow: inset 0 -3px 0 #f0b23e;
  font: 400 14.5px/1.15 "Anton", var(--display, sans-serif); text-transform: uppercase; letter-spacing: .03em; list-style: none; cursor: pointer; transition: background-color .15s; }
.fd-dd > summary::-webkit-details-marker { display: none; }
.fd-dd > summary::marker { content: ""; }
.fd-dd > summary::after { content: ""; width: 7px; height: 7px; flex: none; border-right: 2px solid #f0b23e; border-bottom: 2px solid #f0b23e; transform: translateY(-2px) rotate(45deg); transition: transform .2s; }
.fd-dd[open] > summary::after { transform: translateY(2px) rotate(-135deg); }
.fd-dd > summary:hover { background: #1d3d5c; }
.fd-dd > summary:focus-visible { outline: 3px solid var(--fd-amb); outline-offset: 2px; }
.fd-dd > .fd-in { margin-top: 12px; }
/* los goles, uno a uno */
.fd-lh, .fd-gr { display: grid; grid-template-columns: 52px minmax(0, 1.15fr) 52px minmax(0, 1.3fr) minmax(0, 1.5fr) minmax(0, 1fr); gap: 10px; align-items: center; padding: 10px 12px; }
.fd-lh { background: var(--fd-navy); color: #fff; font: 600 11px var(--fd-e); text-transform: uppercase; letter-spacing: .09em; }
.fd-gr { position: relative; border-bottom: 1px solid var(--fd-line); font: 400 14px/1.3 var(--fd-b); transition: background-color .15s; }
.fd-gr:hover { background: #f5f8fb; }
.fd-gr .fd-go { position: absolute; inset: 0; z-index: 1; }
.fd-gr .fd-go:focus-visible { outline: 3px solid var(--fd-amb); outline-offset: -3px; }
.fd-gr > div { position: relative; }
.fd-gr a.pl { position: relative; z-index: 2; font-weight: 600; color: var(--fd-navy); border-radius: 3px; }
.fd-gr a.pl:hover, .fd-gr a.pl:focus-visible { background: var(--fd-amb-l); }
.fd-gr .fd-j, .fd-gr .fd-mn { font: 400 18px/1 var(--fd-t); color: var(--fd-navy); }
.fd-gr .fd-rv { display: flex; align-items: center; gap: 8px; min-width: 0; font-weight: 700; color: var(--fd-navy); }
.fd-gr .fd-tg { display: inline-block; font: 700 10.5px var(--fd-e); text-transform: uppercase; letter-spacing: .06em; background: var(--fd-cas); color: var(--fd-navy); padding: 3px 7px 2px; }
.fd-gr .fd-tg.sp { background: var(--fd-amb-l); }
.fd-gr .fd-dim { color: var(--fd-mut); }
.fd-gr .fd-m { display: none; }
/* lesiones y bajas */
.fd-res { margin: 0 0 6px; padding: 12px 14px; background: #fff; box-shadow: inset 5px 0 0 var(--fd-amb), 0 1px 0 rgba(18,38,58,.08), 0 14px 30px -22px rgba(18,38,58,.45); font: 600 15px/1.5 var(--fd-l); color: var(--fd-navy); text-align: justify; }
.fd-res .fd-sep { color: #c98f1d; font-weight: 700; }
.fd-res .fd-ahora { background: var(--fd-amb-l); padding: 1px 6px; }
.fd-tira-t { margin: 10px 0 0; font: 700 11px var(--fd-e); text-transform: uppercase; letter-spacing: .09em; color: var(--fd-mut); }
.fd-tira { position: relative; height: 46px; margin: 4px 0 4px; }
.fd-tira .fd-sin { position: absolute; top: 4px; height: 14px; left: 0; background: repeating-linear-gradient(135deg, #e6ecf2 0 4px, #f4f7fa 4px 8px); }
.fd-tira .fd-br { position: absolute; top: 4px; height: 14px; background: var(--fd-amb); box-shadow: inset 0 -3px 0 #c98f1d; min-width: 4px; }
.fd-tira .fd-base { position: absolute; left: 0; right: 0; top: 18px; height: 2px; background: var(--fd-line); }
.fd-tira .fd-hoy { position: absolute; top: 0; height: 22px; border-left: 2px dashed var(--fd-navy); }
.fd-tira .fd-ms { position: absolute; top: 25px; padding-left: 3px; border-left: 1px solid var(--fd-line); height: 16px; font: 600 10px/16px var(--fd-e); text-transform: uppercase; letter-spacing: .05em; color: var(--fd-mut); }
.fd-tk { display: flex; flex-wrap: wrap; gap: 4px 16px; margin: 2px 0 6px; font: 400 12.5px var(--fd-l); color: var(--fd-mut); }
.fd-tk span { display: inline-flex; align-items: center; gap: 6px; }
.fd-tk i { display: inline-block; width: 16px; height: 10px; }
.fd-tk-s { background: repeating-linear-gradient(135deg, #d3dce5 0 3px, #f4f7fa 3px 6px); box-shadow: 0 0 0 1px #c7d0d9; }
.fd-tk-b { background: var(--fd-amb); box-shadow: inset 0 -3px 0 #c98f1d; }
.fd-tk-h { width: 0 !important; height: 12px !important; border-left: 2px dashed var(--fd-navy); margin: 0 3px; }
.fd-eps { display: grid; gap: 12px; margin-top: 12px; }
.fd-ep { display: grid; grid-template-columns: 6px minmax(0, 1fr); background: #fff; box-shadow: 0 1px 0 rgba(18,38,58,.08), 0 14px 30px -22px rgba(18,38,58,.45); }
.fd-ep > i { background: #c7d0d9; }
.fd-ep.on > i { background: var(--fd-amb); }
.fd-ep > div { padding: 14px 16px; min-width: 0; }
.fd-ef { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 12px; }
.fd-ef b { font: 400 21px/1.1 var(--fd-t); text-transform: uppercase; letter-spacing: .03em; color: var(--fd-navy); }
.fd-dias { font: 700 11px var(--fd-e); text-transform: uppercase; letter-spacing: .08em; color: var(--fd-mut); }
.fd-vp { font: 700 11px var(--fd-e); text-transform: uppercase; letter-spacing: .08em; background: var(--fd-amb); color: var(--fd-navy); padding: 3px 8px 2px; }
.fd-mo { margin: 6px 0 0; font: 400 14.5px/1.45 var(--fd-l); color: var(--fg, #14202b); text-align: justify; hyphens: auto; -webkit-hyphens: auto; }
.fd-pc { margin: 12px 0 6px; font: 700 11px/1.4 var(--fd-e); text-transform: uppercase; letter-spacing: .09em; color: var(--fd-mut); text-align: left; }
.fd-ps { display: flex; flex-wrap: wrap; gap: 6px; }
.fd-pp { display: inline-flex; align-items: center; gap: 7px; min-height: 36px; padding: 0 11px 0 8px; background: var(--fd-cas); color: var(--fd-navy); text-decoration: none;
  box-shadow: inset 0 -3px 0 var(--r, #5d6975); font: 700 14px var(--fd-e); letter-spacing: .03em; transition: background-color .15s; }
.fd-pp:hover, .fd-pp:focus-visible { background: var(--fd-amb-l); }
.fd-pp:focus-visible { outline: 3px solid var(--fd-amb); outline-offset: 1px; }
.fd-vr { display: inline-grid; place-items: center; width: 18px; height: 18px; margin-left: 2px; background: var(--r); color: #fff; font: 700 11px/1 var(--fd-e); letter-spacing: 0; }
.fd-pp.g { --r: #2e7d4f; } .fd-pp.e { --r: #5d6975; } .fd-pp.p { --r: #b3362b; }
.fd-pie { margin-top: 14px; }
/* por dónde ataca */
.fd-campo { display: grid; grid-template-columns: minmax(0, 420px) minmax(0, 1fr); gap: 8px 30px; align-items: start; }
.fd-cw { min-width: 0; }
.fd-lados { display: flex; justify-content: space-between; margin: 0 0 6px; font: 700 11px var(--fd-e); letter-spacing: .09em; text-transform: uppercase; color: var(--fd-navy); }
.fd-cv { display: block; width: 100%; height: auto; box-shadow: 0 2px 8px rgba(18,38,58,.12); }
.fd-pasto { fill: #2f7a4a; }
.fd-cz { fill: #f0b23e; opacity: .17; }
.fd-cl { fill: none; stroke: #12263a; stroke-width: .5; stroke-dasharray: 2 1.6; opacity: .7; }
.fd-l { fill: none; stroke: rgba(255,255,255,.75); stroke-width: .35; }
.fd-t { fill: none; stroke: rgba(255,255,255,.6); stroke-width: 1.6; stroke-linecap: round; }
.fd-g { fill: #f0b23e; stroke: #12263a; stroke-width: .55; }
.fd-key { display: flex; gap: 6px 16px; flex-wrap: wrap; margin: 10px 0 0; font: 400 12.5px var(--fd-l); color: var(--fd-mut); }
.fd-key i { display: inline-block; width: 11px; height: 11px; margin-right: 6px; vertical-align: -1px; border-radius: 50%; }
.fd-k-t { background: #fff; box-shadow: 0 0 0 1px #9aa7b4; } .fd-k-g { background: #f0b23e; box-shadow: 0 0 0 1.5px #12263a; } .fd-k-c { border-radius: 0 !important; background: #508448; box-shadow: 0 0 0 1px rgba(18,38,58,.35); }   /* el mismo verde que los lados del campo */
.fd-pa .fd-rw { grid-template-columns: 80px minmax(0, 1fr) 118px; }
@media (max-width: 760px) {
  .fd-g2, .fd-campo { grid-template-columns: minmax(0, 1fr); gap: 10px; }
  .fd-rw { grid-template-columns: minmax(0, 1fr) 112px; gap: 6px 10px; }
  .fd-rw .fd-lb { grid-column: 1 / -1; }
  .fd-pa .fd-rw { grid-template-columns: minmax(0, 1fr) 112px; }
  .fd-lh { display: none; }
  .fd-gr { grid-template-columns: 38px minmax(0, 1fr) 46px; gap: 5px 10px; padding: 12px 6px; }
  .fd-gr .fd-c4, .fd-gr .fd-c5, .fd-gr .fd-c6 { grid-column: 2 / -1; }
  .fd-gr .fd-m { display: inline; font: 600 10px var(--fd-e); letter-spacing: .08em; text-transform: uppercase; color: var(--fd-mut); margin-right: 6px; }
  .fd-socio .fd-sn { font-size: 24px; }
  .fd-ef b { font-size: 18px; }
  .fd-res { font-size: 14px; }
  .fd-ep > div { padding: 12px; }
}
@media (prefers-reduced-motion: no-preference) {
  .fd-fill { animation: fd-grow .8s cubic-bezier(.3,.8,.3,1) backwards .1s; }
  .fd-g { animation: fd-pop .45s ease backwards; animation-delay: calc(var(--i, 0) * 40ms + .2s); transform-box: fill-box; transform-origin: center; }
  .fd-ep { animation: fd-up .4s ease backwards; animation-delay: calc(var(--i, 0) * 70ms); }
  .fd-dd[open] .fd-gr { animation: fd-up .3s ease backwards; animation-delay: calc(var(--i, 0) * 25ms); }
  .fd-sq i.on { animation: fd-pop .35s ease backwards; animation-delay: calc(var(--i, 0) * 50ms + .15s); }
}
@keyframes fd-grow { from { transform: scaleX(0); } }
@keyframes fd-pop { from { opacity: 0; transform: scale(.2); } }
@keyframes fd-up { from { opacity: 0; transform: translateY(8px); } }
"""


def recursos() -> str:
    """<style> con las clases «fd-» de los tres bloques (una vez por página)."""
    return f"<style id='fd-css'>{CSS}</style>"


# ----------------------------------------------------------------------------------------------- el navegador (fichas de jugador)
JS_FD = r"""
(() => {
  if (window.LabFd) return;
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const PAL = ["cero", "un", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve"];
  const w = (n, uno = "un") => n === 1 ? uno : (n >= 0 && n <= 9) ? PAL[n] : String(n);   // del uno al nueve, en letra
  const W = s => s.charAt(0).toUpperCase() + s.slice(1);
  const PCT = n => n + "\u202f%";
  const pc = (a, b) => b ? Math.round(100 * a / b) : 0;
  const lista = a => a.length > 1 ? a.slice(0, -1).join(", ") + (/^(i|hi)(?!e)/i.test(String(a[a.length - 1]).replace(/<[^>]+>/g, "")) ? " e " : " y ") + a[a.length - 1] : a.join("");
  const MES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
  const MC = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
  const dd = s => { const [y, m, d] = s.split("-").map(Number); return {y, m, d}; };
  const dl = s => { const x = dd(s); return `${x.d} de ${MES[x.m - 1]}`; };
  const dly = s => `${dl(s)} de ${dd(s).y}`;
  const ut = s => { const x = dd(s); return Date.UTC(x.y, x.m - 1, x.d); };
  const dias = (a, b) => Math.round((ut(b) - ut(a)) / 864e5);
  const hoyS = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
  const hay = id => window.LabSec && window.LabSec.hay ? window.LabSec.hay(id) : !!document.getElementById(id);   // ¿tiene ficha en el panel?
  const slug = m => "p-" + String(m).normalize("NFKD").replace(/[\u0300-\u036f]/g, "").replace(/[^A-Za-z0-9]+/g, "-").replace(/^-+|-+$/g, "").toLowerCase();
  const href = m => { const s = slug(m); return hay(s + "-final") ? "#" + s + "-final" : hay(s) ? "#" + s : "#a/" + encodeURIComponent(m); };
  const cr = (c, s) => c ? `<i class="cr crx crx-${esc(c)}" style="--s:${s}px" aria-hidden="true"></i>` : "";
  const nm = (n, id) => id ? `<a class="pl" href="#j/${esc(id)}">${esc(n)}</a>` : `<b>${esc(n)}</b>`;
  const pleg = (btn, body) => `<details class="pl-dd pl-s"><summary>${esc(btn)}</summary><div class="pl-in">${body}</div></details>`;   // lo secundario, plegado (20/12/2026)
  const sec = (cls, tit, body) => `<section class="axc fd-sec ${cls}"><header class="axc-h"><h3>${esc(tit)}</h3></header>${body}</section>`;

  // ---------------------------------------------------------------- 1 · cómo le llegan los goles
  const TIPOS = [["Pase", "Pase de un compañero, al pie o a la cabeza"], ["Pase en profundidad", "A la espalda de la defensa"], ["Centro", "Balón colgado al área desde un lado"],
    ["Balón parado", "Faltas y otras jugadas a balón parado"], ["Contraataque", "Salida rápida tras robar el balón"], ["Sin pase", "Jugada suya"], ["Penalti", "Desde los once metros"], ["Córner", "Tras un saque de esquina"]];
  const CUERPO = [["Pie izquierdo", "Con la zurda"], ["Pie derecho", "Con la diestra"], ["De cabeza", "Remate de cabeza"]];
  const MUCHO = 0.12;   // si la liga marca al menos el 12 % de sus goles así, la fila sale aunque sea un cero
  const fila = (lab, aclara, k, n, kl, nl, cls) => { const me = pc(k, n), lg = pc(kl, nl);
    return `<div class="fd-rw"><div class="fd-lb"><b>${esc(lab)}</b><small>${esc(aclara)}</small></div>
      <div class="fd-bar" role="img" aria-label="${k} de ${n}; la media de la liga, el ${lg} %"><i class="fd-fill${cls || ""}" style="--w:${me}%"></i><i class="fd-mk" style="--x:${lg}%"></i></div>
      <div class="fd-v"><b>${k}</b> de ${n}<small>en la liga, el ${PCT(lg)}</small></div></div>`; };
  function goles(J) {
    const G = J.fdg.g, L = J.fdg.l, n = G.length, nl = L[0];
    const ct = TIPOS.map((_, i) => G.filter(g => g[5] === i).length), cc = CUERPO.map((_, i) => G.filter(g => g[6] === i).length);
    const tipos = TIPOS.map((t, i) => [t, ct[i], L[1][i]]).filter(x => x[1] > 0 || x[2] / nl >= MUCHO).sort((a, b) => b[1] - a[1] || b[2] - a[2]);
    const cuerpos = CUERPO.map((t, i) => [t, cc[i], L[2][i]]).filter(x => x[1] > 0 || x[2] / nl >= MUCHO);
    // quién le da los pases
    const ps = {}; G.forEach(g => { if (g[7]) { const p = ps[g[7]] || (ps[g[7]] = [0, g[8]]); p[0]++; if (g[8]) p[1] = g[8]; } });
    const soc = Object.entries(ps).sort((a, b) => b[1][0] - a[1][0] || a[0].localeCompare(b[0], "es"));
    const conPase = soc.reduce((a, x) => a + x[1][0], 0), top = soc.length ? soc[0][1][0] : 0;
    const tops = soc.filter(x => x[1][0] === top), resto = soc.filter(x => x[1][0] < top);
    const N = x => nm(x[0], x[1][1]);
    let frase;
    if (!conPase) frase = `Ninguno de sus ${w(n)} goles llegó con el pase de un compañero.`;
    else {
      frase = conPase === n ? `Todos sus ${w(n)} goles llegaron con el pase de un compañero`
        : `${W(w(conPase, "uno"))} de sus ${w(n)} goles ${conPase === 1 ? "llegó" : "llegaron"} tras el pase de un compañero`;
      if (top >= 2) frase += tops.length === 1 ? `; el que más se los ha dado es ${N(tops[0])}, con ${w(top, "uno")}`
        : `; los que más se los han dado son ${lista(tops.map(N))}, con ${w(top, "uno")} cada uno`;
      else frase += "; ningún compañero le ha dado más de uno";
      frase += ".";
    }
    let socio = "";
    if (top >= 2) {
      const unico = tops.length === 1, segundo = resto.length ? resto[0][1][0] : 0, otros = unico ? resto : [];
      const todos1 = otros.length && otros.every(x => x[1][0] === 1);
      socio = `<div class="fd-socio"><small>${unico ? "Su socio" : "Sus socios"}</small><div class="fd-sn">${lista(tops.map(N))}</div>
        <p>${W(w(top))} de sus ${w(n)} goles${unico ? "" : " cada uno"}.${unico && segundo ? ` Nadie más le ha dado más de ${w(segundo, "uno")}.` : ""}</p>
        <div class="fd-sqs" aria-hidden="true">${tops.map(x => `<div class="fd-sqr">${unico ? "" : `<span>${esc(x[0])}</span>`}<div class="fd-sq" style="--n:${n}">${Array.from({length: n}, (_, i) => `<i class="${i < top ? "on" : ""}" style="--i:${i}"></i>`).join("")}</div></div>`).join("")}</div>
        ${otros.length ? `<p class="fd-otros">${todos1
          ? `${otros.length === 1 ? "Otro compañero le ha dado un gol" : `Otros ${w(otros.length)} compañeros le han dado un gol cada uno`}: ${lista(otros.slice(0, 6).map(N))}${otros.length > 6 ? ` y ${otros.length - 6} más` : ""}.`
          : `Los demás: ${lista(otros.slice(0, 6).map(x => `${N(x)} (${x[1][0]})`))}${otros.length > 6 ? ` y ${otros.length - 6} más` : ""}.`}</p>` : ""}</div>`;
    }
    const lst = G.map((g, i) => { const [j, m, c, riv, mi, t, cu, pa, pid] = g;
      return `<div class="fd-gr" style="--i:${i}"><a class="fd-go" href="${esc(href(m))}" aria-label="Ver el partido contra ${esc(riv)}, minuto ${mi}"></a>
        <div class="fd-j"><span class="fd-m">J</span>${j}</div><div class="fd-rv">${cr(c, 22)}<span>${esc(riv)}</span></div><div class="fd-mn">${mi}'</div>
        <div class="fd-c4"><span class="fd-m">Pase de</span>${pa ? nm(pa, pid) : '<span class="fd-dim">—</span>'}</div>
        <div class="fd-c5"><span class="fd-tg${t === 5 || t === 6 || t === 7 ? " sp" : ""}">${esc(TIPOS[t][0])}</span></div>
        <div class="fd-c6"><span class="fd-m">Remate</span>${cu < 3 ? esc(CUERPO[cu][0]) : "—"}</div></div>`; }).join("");
    return sec("fd-go-s", "Cómo le llegan los goles", `<p class="fd-txt">${frase}</p>` + pleg("Ver cómo le llegan los goles", `
      <div class="fd-g2"><div class="fd-bl"><h4>De qué tipo son</h4>${tipos.map(x => fila(x[0][0], x[0][1], x[1], n, x[2], nl)).join("")}
        <p class="fd-leg"><i class="fd-mk-s"></i><span>La marca es la media de la liga en los ${nl} goles de esta temporada. Si la barra llega más lejos que la marca, le llegan más goles así que al resto.</span></p></div>
      <div class="fd-bl">${socio}<h4>Con qué remata</h4>${cuerpos.map(x => fila(x[0][0], x[0][1], x[1], n, x[2], nl, " am")).join("")}</div></div>
      <details class="fd-dd pl-dd"><summary>Los ${n} goles, uno a uno</summary><div class="fd-in"><div class="fd-lh"><div>Jor.</div><div>Rival</div><div>Min.</div><div>Pase de</div><div>Tipo</div><div>Remate</div></div>${lst}</div></details>
      <p class="fd-nota">Goles de Liga de esta temporada. Pulsa un gol para ver el partido.</p>`));
  }

  // ---------------------------------------------------------------- 2 · lesiones y bajas
  const LESION = /lesi|rotur|fractur|esguinc|distens|sobrecarg|contractur|ligament|menisc|tend[ií]|muscul|gemelo|rodilla|tobillo|pubalgia|cirug|operad|edema|elongac|hombro|isquio|aductor|cu[aá]driceps|fisura|luxaci/i;
  const SANCION = /sanci|roja|apercib|ciclo|suspend/i;
  const estado = m => !m ? "de baja" : SANCION.test(m) ? "sancionado" : LESION.test(m) ? "lesionado" : "de baja";
  // la vuelta, ya calculada en Python con la regla de toda la web (bajas.vuelta)
  const vuelve = (v, pre) => v.k === "fuera" ? pre + "fuera el resto de la temporada" : `${pre}vuelta prevista ${v.k === "fecha" ? "el " : v.k === "mes" ? "en " : ""}${v.k === "temporada" ? "para " : ""}${v.t}`;
  function bajas(J) {
    const B = J.fdb, E = B.e.slice().sort((a, b) => a.d < b.d ? 1 : -1), hoy = hoyS();   // la más reciente, arriba
    const perd = E.reduce((a, x) => a + x.p.length, 0), act = E.find(x => !x.h);
    const trozos = [`${W(w(E.length, "una"))} ${E.length === 1 ? "baja" : "bajas"} esta temporada`,
      perd ? `se ha perdido ${w(perd)} ${perd === 1 ? "partido" : "partidos"}` : "no se ha perdido ningún partido"];
    if (act) trozos.push(`<span class="fd-ahora">ahora mismo, ${estado(act.m)}${act.vt ? vuelve(act.vt, ": ") : ""}</span>`);
    const resumen = `<p class="fd-res">${trozos.join('<span class="fd-sep"> · </span>')}</p>`;
    // tira de la temporada por meses
    const ini = "2026-08-01", fin = "2027-06-01", tot = dias(ini, fin), pos = s => Math.max(0, Math.min(100, 100 * dias(ini, s) / tot));
    let tira = `<div class="fd-tira" aria-hidden="true">`;
    if (B.i > ini) tira += `<div class="fd-sin" style="width:${pos(B.i).toFixed(2)}%"></div>`;
    tira += `<div class="fd-base"></div>`;
    E.forEach(x => { const a = pos(x.d), z = pos(x.h || hoy); tira += `<div class="fd-br" style="left:${a.toFixed(2)}%;width:${Math.max(0, z - a).toFixed(2)}%"></div>`; });
    for (let m = 7; m < 17; m++) { const s = `${m < 12 ? 2026 : 2027}-${String(m % 12 + 1).padStart(2, "0")}-01`; tira += `<div class="fd-ms" style="left:${pos(s).toFixed(2)}%">${MC[m % 12]}</div>`; }
    if (hoy > ini && hoy < fin) tira += `<div class="fd-hoy" style="left:${pos(hoy).toFixed(2)}%"></div>`;
    tira += `</div>`;
    const leyenda = `<p class="fd-tk">${B.i > ini ? `<span><i class="fd-tk-s"></i>Sin datos apuntados</span>` : ""}<span><i class="fd-tk-b"></i>De baja</span>${hoy > ini && hoy < fin ? `<span><i class="fd-tk-h"></i>Hoy</span>` : ""}</p>`;
    const tarjetas = E.map((x, i) => {
      const a = dd(x.d), abierta = !x.h, nd = dias(x.d, x.h || hoy) + 1;
      const f = abierta ? `Desde el ${dl(x.d)}` : x.h === x.d ? `El ${dl(x.d)}` : (dd(x.h).m === a.m && dd(x.h).y === a.y) ? `Del ${a.d} al ${dl(x.h)}` : `Del ${dl(x.d)} al ${dl(x.h)}`;
      const pp = x.p.map(p => { const g = p[4] > p[5] ? "g" : p[4] < p[5] ? "p" : "e", r = g === "g" ? "victoria" : g === "p" ? "derrota" : "empate";
        return `<a class="fd-pp ${g}" href="${esc(href(p[1]))}" aria-label="${esc(p[3])}, ${p[6] ? "en casa" : "fuera"}, el ${dl(p[0])}: ${r} por ${p[4]}-${p[5]}" title="${esc(p[3])} · ${p[6] ? "en casa" : "fuera"} · ${dl(p[0])}">${cr(p[2], 20)}${p[4]}-${p[5]}<b class="fd-vr" aria-hidden="true">${g === "g" ? "V" : g === "p" ? "D" : "E"}</b></a>`; }).join("");
      let cab = x.p.length ? `${abierta ? "Se ha perdido" : "Se perdió"} ${w(x.p.length)} ${x.p.length === 1 ? "partido" : "partidos"} de su equipo` : abierta ? "Todavía no se ha perdido ningún partido" : "No se perdió ningún partido";
      if (x.u && x.p.length) cab = `Sin jugar desde el ${dl(x.u)}. ${cab}`;   // apuntada tarde: el último partido que jugó
      if (abierta && x.q) cab += `. Le ${x.q === 1 ? "queda un partido" : `quedan ${w(x.q)} partidos`} por jugar hasta esa fecha`;
      return `<article class="fd-ep${abierta ? " on" : ""}" style="--i:${i}"><i></i><div><div class="fd-ef"><b>${f}</b><span class="fd-dias">${nd} ${nd === 1 ? "día" : "días"}</span>${x.vt && abierta ? `<span class="fd-vp">${x.vt.k === "fuera" ? "Fuera el resto de la temporada" : "Vuelta prevista · " + x.vt.t}</span>` : ""}</div>
        ${x.m ? `<p class="fd-mo">${esc(x.m)}</p>` : ""}<p class="fd-pc">${esc(cab)}</p>${pp ? `<div class="fd-ps">${pp}</div>` : ""}</div></article>`; }).join("");
    return sec("fd-ba-s", "Lesiones y bajas", resumen + pleg("Ver las lesiones y bajas", `<p class="fd-tira-t">La temporada por meses</p>${tira}${leyenda}<div class="fd-eps">${tarjetas}</div>
      <p class="fd-nota fd-pie">Bajas apuntadas desde el ${dly(B.i)}.</p>`));
  }

  // ---------------------------------------------------------------- montaje
  function jugador(id, J, host) {
    const ax = host && host.querySelector(".ax"); if (!ax || !J) return;
    ax.querySelectorAll(".fd-sec").forEach(x => x.remove());
    if (J.fdg && J.fdg.g && J.fdg.g.length >= 3) {      // después del mapa de tiros o de «Cómo marca»
      const mt = ax.querySelector(".fe-mt"), prev = (mt && mt.closest(".axc")) || ax.querySelector("section.fe-cm-sec") || ax.querySelector(".ax-hero");
      if (prev) prev.insertAdjacentHTML("afterend", goles(J));
    }
    if (J.fdb && J.fdb.e && J.fdb.e.length) {
      // 21/12/2026 (P23): si está de baja ahora, justo después de «Sus últimos partidos»; si no, donde estaba: antes de «De dónde viene»
      const par = J.st && ax.querySelector(".jp-par");
      if (par) par.insertAdjacentHTML("afterend", bajas(J));
      else {
        const tit = x => ((x.querySelector && x.querySelector("h3") || {}).textContent || "").trim();
        const hijos = [...ax.children], por = t => hijos.find(x => tit(x) === t);
        const antes = por("De dónde viene") || por("Con la selección") || hijos.find(x => tit(x).indexOf("temporada a temporada") > 0);
        if (antes) antes.insertAdjacentHTML("beforebegin", bajas(J)); else ax.insertAdjacentHTML("beforeend", bajas(J));
      }
    }
  }
  window.LabFd = {jugador};
})();
"""

JS = "<script>" + JS_FD + "</script>"
