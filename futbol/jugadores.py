"""Ficha de cada jugador: su trayectoria en Primera (desde 2015-16) y Segunda (desde 2021-22) (equipos, temporadas, partidos, minutos,
goles, asistencias, tiros, tarjetas) y sus últimos partidos. Con las estadísticas de ESPN partido a partido que ya
guarda el Laboratorio: no se descarga nada nuevo. Se escribe en reports/[segunda/]jugadores/<temporada>.json y el
panel lo carga solo al abrir una ficha (#j/<id>)."""
from __future__ import annotations

import hashlib
import json
import sqlite3

import pandas as pd

from . import config

LIGAS = {"Primera": config.ROOT / "data" / "futbol.db", "Segunda": config.ROOT / "data" / "segunda" / "futbol.db"}
POS = {"G": "Portero", "D": "Defensa", "CD": "Central", "CD-L": "Central", "CD-R": "Central", "LB": "Lateral izquierdo",
       "RB": "Lateral derecho", "LWB": "Carrilero izquierdo", "RWB": "Carrilero derecho", "DM": "Mediocentro defensivo",
       "CM": "Centrocampista", "CM-L": "Centrocampista", "CM-R": "Centrocampista", "M": "Centrocampista", "AM": "Mediapunta",
       "AM-L": "Extremo izquierdo", "AM-R": "Extremo derecho", "LM": "Interior izquierdo", "RM": "Interior derecho", "LW": "Extremo izquierdo",
       "RW": "Extremo derecho", "F": "Delantero", "CF-L": "Delantero", "CF-R": "Delantero", "ST": "Delantero", "LF": "Delantero",
       "RF": "Delantero", "LCF": "Delantero", "RCF": "Delantero", "LCM": "Centrocampista", "RCM": "Centrocampista", "SW": "Central",
       "SUB": None}
COLS = {"minutes": "min", "totalGoals": "gol", "goalAssists": "asi", "totalShots": "tir", "yellowCards": "am", "redCards": "ro"}


def _cid(team: str) -> str:
    """Clase del escudo en el panel (la misma que pone crests.img)."""
    return hashlib.md5(team.encode()).hexdigest()[:8]


def _cargar() -> pd.DataFrame:
    partes = []
    for liga, path in LIGAS.items():
        if not path.exists():
            continue
        with sqlite3.connect(path) as con:
            ps = pd.read_sql("SELECT * FROM player_stats", con)
            m = pd.read_sql("SELECT match_id, season, date, home, away, fthg, ftag FROM matches", con)
        partes.append(ps.merge(m, on="match_id", how="left").assign(liga=liga))
    D = pd.concat(partes, ignore_index=True) if partes else pd.DataFrame()
    if not D.empty:
        D["player_id"] = D.player_id.astype(str)
        D["date"] = pd.to_datetime(D.date)
    return D


def puesto(pos) -> str | None:
    """Puesto de la ficha del jugador: el que más veces ha ocupado saliendo de titular (el banquillo, «SUB», no cuenta)."""
    pos = pd.Series(pos).dropna()
    pos = pos[pos != "SUB"]
    return POS.get(pos.mode().iloc[0]) if len(pos) else None


def linea(p: str | None) -> str:
    """Línea de la plantilla (POR, DEF, MED, DEL) de un puesto escrito como en la ficha; "" si no se sabe."""
    t = (p or "").lower()
    if "porter" in t:
        return "POR"
    if any(k in t for k in ("medio", "mediapunta", "centrocamp", "interior", "pivote")):      # antes que «defensivo» y «punta»
        return "MED"
    if any(k in t for k in ("central", "lateral", "carrilero", "defensa", "líbero")):
        return "DEF"
    if any(k in t for k in ("extremo", "delanter", "punta", "ariete")):
        return "DEL"
    return ""


_LINEAS: dict = {}


def lineas() -> dict[str, str]:
    """id del jugador → línea (POR, DEF, MED, DEL) para «La plantilla» de la ficha de equipo, con la misma fuente y el
    mismo criterio que la ficha del jugador: el puesto en el que más ha salido de titular en Primera y Segunda (todas
    las temporadas) o el corregido a mano. Quien nunca ha sido titular (el portero suplente, el canterano) no tiene
    puesto en su ficha: va por la posición de su biografía de ESPN."""
    from . import correcciones
    from .biografias import BIO, cargar as _bios
    clave = tuple((str(p), p.stat().st_mtime if p.exists() else 0) for p in (*LIGAS.values(), BIO, correcciones.FILE))
    if _LINEAS.get("clave") != clave:
        out = {str(pid): linea(b.get("pos")) for pid, b in _bios().items() if isinstance(b, dict)}
        partes = []
        for path in LIGAS.values():
            if not path.exists():
                continue
            con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
            try:
                partes.append(pd.read_sql("SELECT player_id, pos FROM player_stats WHERE starter = 1 AND minutes > 0 AND pos IS NOT NULL", con))
            finally:
                con.close()
        if partes:
            D = pd.concat(partes, ignore_index=True)
            for pid, pos in D.groupby(D.player_id.astype(str)).pos:
                g = linea(puesto(pos))
                if g:
                    out[pid] = g
        for pid, c in correcciones.cargar().items():
            if isinstance(c, dict) and linea(c.get("pos")):
                out[str(pid)] = linea(c["pos"])
        _LINEAS.update(clave=clave, d={k: v for k, v in out.items() if v})
    return _LINEAS["d"]


def etapas(cl: list[dict]) -> list[dict]:
    """Temporadas seguidas en el mismo club, juntas: {club, ligas, desde, hasta, n temporadas}."""
    # dentro de una misma temporada (fichajes a mitad), primero el club en el que ya estaba
    orden, previo = [], None
    for t in dict.fromkeys(c["t"] for c in cl):
        grupo = [c for c in cl if c["t"] == t]
        grupo.sort(key=lambda c: c["e"] != previo)
        orden += grupo
        previo = grupo[-1]["e"]
    out = []
    for c in orden:
        c = {**c, "l": {"LaLiga": "Primera"}.get(c["l"], c["l"])}
        if out and out[-1]["e"] == c["e"]:
            out[-1]["h"] = c["t"]
            if c["l"] not in out[-1]["l"]:
                out[-1]["l"].append(c["l"])
            out[-1]["n"] += 1
        else:
            out.append({"e": c["e"], "c": _cid(c["e"]), "l": [c["l"]], "d": c["t"], "h": c["t"], "n": 1})
    return out


# ---- «De dónde viene» y «Con la selección», formato «Recorrido» (boceto B, elegido el 10/12/2026) ----
import re as _re

# nombre del club como se dice (Wikidata trae a veces el nombre legal, el de otro idioma o con siglas)
_LIMPIO = {"S.L. Benfica B": "Benfica B", "F. C. Bayern Múnich": "Bayern de Múnich", "Lille Olympique Sporting Club": "Lille",
           "A.S. Monaco": "Mónaco", "AS Monaco FC II": "Mónaco B", "A.S. Roma": "Roma", "Paris Saint-Germain FC": "PSG", "Rosenborg Ballklub": "Rosenborg",
           "F.K. Bodø/Glimt": "Bodø/Glimt", "KAA Gent": "Gante", "Stade Lavallois Mayenne": "Laval", "Dijon Côte d'Or": "Dijon",
           "A.S. Saint-Étienne": "Saint-Étienne", "A.C. Milan": "Milan", "Sport Clube Beira-Mar": "Beira-Mar", "Sporting Clube Olhanense": "Olhanense",
           "União Desportiva de Leiria": "União de Leiria", "NK Olimpija Ljubljana": "Olimpija de Liubliana", "Laguna S.A.D": "Laguna",
           "Olympique de Marsella": "Marsella", "Celta de Vigo B": "Celta B", "1. FSV Mainz 05": "Mainz", "TSG 1899 Hoffenheim": "Hoffenheim",
           "TSG 1899 Hoffenheim II": "Hoffenheim B", "Società Sportiva Lazio": "Lazio", "Società Sportiva Napoli": "Nápoles", "SSC Napoli": "Nápoles",
           "Napoli": "Nápoles", "Unione Sportiva Sassuolo": "Sassuolo", "Genoa Cricket &": "Genoa", "Atalanta Bergamasca": "Atalanta",
           "Bologna 1909": "Bolonia", "Parma 1913": "Parma", "Centre d'Esports Sabadell": "Sabadell", "Centre d'Esports Sabadell B": "Sabadell B",
           "Asociación Deportiva Ceuta": "Ceuta", "Agrupación Deportiva Alcorcón SAD": "Alcorcón", "Real Club Recreativo de Huelva": "Recreativo de Huelva",
           "Club Lleida Esportiu": "Lleida", "Royal Sporting Club Anderlecht": "Anderlecht", "Training Center of Racing Club of Strasbourg": "Estrasburgo B",
           "Manchester City Reserves and Academy": "Manchester City B", "Albacete Balompié": "Albacete", "Stade Brestois 29": "Brest",
           "Lorient-Bretagne Sud": "Lorient", "FC Red Bull Salzburgo": "Salzburgo", "Willem II Tilburg": "Willem II", "Bayer 04 Leverkusen": "Bayer Leverkusen",
           "Sporting Clube de Braga": "Braga", "S.C. Braga B": "Braga B", "Club Atlético River Plate": "River Plate", "Excelsior Rotterdam": "Excelsior",
           "Feyenoord Rotterdam": "Feyenoord", "Ajax de Ámsterdam": "Ajax", "Inter de Milán": "Inter", "ACF Fiorentina": "Fiorentina", "U.S. Lecce": "Lecce",
           "Sevilla Atlético Club": "Sevilla Atlético", "Real Betis cantera": "Real Betis (cantera)", "Barcelona Juvenil \"A\"": "Barcelona (juvenil)",
           "Villarreal \"Juvenil\"": "Villarreal (juvenil)", "Numancia de Soria": "Numancia", "Numancia de Soria B": "Numancia B"}
_SIG = {"Manchester City": "MCI", "Manchester United": "MUN", "Borussia Dortmund": "BVB", "Saint-Étienne": "ASSE", "PSG": "PSG", "Marsella": "OM",
        "Bayern de Múnich": "FCB", "River Plate": "RIV", "Boca Juniors": "BOC"}
_GENW = _re.compile(r"^(real|club|sporting|olympique|stade|sport|clube|atl[eé]tico|uni[oó]n|uni[aã]o|deportivo|ad|cd|ud|sd|de|del|la|el|fc|cf|ss|ssc|as|ac)$", _re.I)
_FIL = _re.compile(r'\s+(B|C|"C"|II|"A"|"B")$|\s+(Promesas|Mestalla|Castilla|Atlètic|Vetusta|Fortuna|Ilicitano|Atlético|Atlético Club|cantera)$'
                   r'|\bJuvenil\b|Reserves and Academy|^(Bilbao Athletic|Basconia)$|^Training Center')
_REG = _re.compile(r"Euskadi|Cataluña|Galicia|Andalucía|País Vasco|Canarias|Asturias")
_EN = {"Turkey": "Turquía", "United States": "Estados Unidos", "Georgia": "Georgia", "British Virgin Islands": "Islas Vírgenes Británicas",
       "England": "Inglaterra", "France": "Francia", "Germany": "Alemania", "Netherlands": "Países Bajos", "Belgium": "Bélgica"}


def nombre_club(e: str) -> str:
    e = str(e).strip()
    if e in _LIMPIO:
        return _LIMPIO[e]
    e = _re.sub(r"^(S\.L\.|A\.S\.|A\.C\.|F\. ?C\.|FC|F\.K\.|NK|KAA|KRC|GNK|AFC|U\.S\.|SC)\s+", "", e)
    return _re.sub(r"\s+(FC|CF|S\.A\.D\.?|SAD|Ballklub)$", "", e)


def nombre_sel(e: str) -> str:
    """«Masculina de fútbol sub-19 de España» -> «España sub-19»; «Turkey national under-16 football team» -> «Turquía sub-16»."""
    e = str(e).strip()
    m = _re.match(r"^Masculina de fútbol (sub-\d\d) de (.+)$", e)
    if m:
        return f"{m[2]} {m[1]}"
    m = _re.match(r"^(.+?) (?:men's )?national under-(\d\d) (?:football|soccer) team$", e)
    if m:
        return f"{_EN.get(m[1], m[1])} sub-{m[2]}"
    m = _re.match(r"^(.+?) (?:men's )?national (?:football|soccer) team$", e)
    return _EN.get(m[1], m[1]) if m else _EN.get(e, e)


def sigla(n: str) -> str:
    """Siglas de la placa de un club sin escudo: tres letras de su palabra distintiva («TEG», «OLH», «HIL»)."""
    import unicodedata
    if n in _SIG:
        return _SIG[n]
    w = [x for x in _re.split(r"[\s\-/]+", _re.sub(r"^Al-", "", n)) if x and not _GENW.match(x)]
    b = "".join(c for c in unicodedata.normalize("NFKD", (w[0] if w else n)) if not unicodedata.combining(c))
    return _re.sub(r"[^A-Za-z0-9]", "", b)[:3].upper() or n[:3].upper()


def _anio(v) -> int | None:
    """Año de una fecha de Wikidata o de una temporada de ESPN («2018-19» -> 2018); None si no hay o es «valor desconocido»."""
    m = _re.match(r"^(\d{4})", str(v or ""))
    return int(m[1]) if m else None


def _plano(t: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKD", str(t)) if not unicodedata.combining(c)).lower()


AHORA = 2026   # año en curso de la temporada 2026-27 (los pasos abiertos llegan hasta aquí para ver qué cae dentro de qué)


def recorrido(B: dict, actual: str, fn: str | None, esc: dict) -> list[dict]:
    """Etapas de «De dónde viene», de la más antigua a la de ahora: {n nombre, c escudo, sg siglas, d, h, pj, gol, lg ligas,
    t etiqueta (hoy, fil, ces, can), de club que lo cedió}. `esc` recoge los escudos usados (id -> data URI)."""
    from . import crests as _cr
    if B.get("wcl"):
        xs = [{"e": x["e"], "d": _anio(x.get("d")), "h": _anio(x.get("h")), "pj": x.get("pj"), "gol": x.get("gol")} for x in B["wcl"]]
    else:       # sin Wikidata, las ligas de clubes de ESPN (temporadas «2018-19»: la etapa acaba el año siguiente)
        xs = [{"e": x["e"], "d": _anio(x.get("d")), "h": (_anio(x.get("h")) or 0) + (1 if "-" in str(x.get("h")) else 0) or None,
               "lg": [l for l in (x.get("l") or []) if l]} for x in (B.get("et") or [])]
    by = _anio(fn)
    out: list[dict] = []
    for x in xs:
        x["n"] = nombre_club(x["e"])
        p = out[-1] if out else None
        # el mismo club dos veces seguidas y una sin cifras (Cancelo: Barcelona 2026-2026 y 2026-…): una sola etapa
        if p and p["n"] == x["n"] and (p.get("pj") is None or x.get("pj") is None) and (p["h"] is None or x["d"] is None or x["d"] <= p["h"]):
            p["d"] = p["d"] if p["d"] is not None else x["d"]
            p["h"] = x["h"]
            for k in ("pj", "gol"):
                v = (p.get(k) or 0) + (x.get(k) or 0)
                p[k] = v if (p.get(k) is not None or x.get(k) is not None) else None
            continue
        out.append(x)
    ya = _plano(actual)
    es_actual = lambda x: ya in _plano(x["n"]) or _plano(x["n"]) in ya or _cr.club(x["e"])[0] == _cr.club(actual)[0] is not None
    if out and not B.get("wcl") and es_actual(out[-1]):
        out[-1]["h"] = None                          # ESPN: la temporada de ahora sigue abierta
    if not any(es_actual(x) for x in out[-2:]):     # Wikidata aún no tiene su club de ahora
        out.append({"e": actual, "n": actual, "d": None, "h": None})
    fin = lambda x: x["h"] if x["h"] is not None else AHORA
    fil = lambda x: bool(_FIL.search(x["e"])) or x.get("_fp")
    joven = lambda x: by and x["d"] and x["d"] - by < 18 and not x.get("pj")
    for x in out:
        k, uri, padre = _cr.club(x["e"])
        x["_fp"] = padre
        if k:
            cid = _cid(k)
            esc[cid] = uri
            x["c"] = cid
        else:
            x["sg"] = sigla(x["n"])
    for i, x in enumerate(out):
        hoy = i == len(out) - 1 and x["h"] is None and es_actual(x)
        # cedido: la etapa cae dentro de la de otro club (que no es su filial ni su cantera) y empieza antes de que acabe; si empiezan
        # el mismo año, el otro club tiene que seguir dos años más (Oblak al Beira-Mar sí; Aubameyang al Barça, que luego fue al
        # Chelsea, no); si es la de ahora, el club que lo cedió tiene que seguir abierto (Cancelo y Aubameyang no están cedidos)
        pa = None if x["d"] is None else next((o for o in out if o is not x and not fil(o) and not joven(o) and o["n"] != x["n"] and o["d"] is not None
                                                 and o["d"] <= x["d"] and (o["h"] is None if hoy else
                                                 (x["d"] < fin(o) and fin(x) <= fin(o) and (o["d"] < x["d"] or fin(o) - fin(x) >= 2)))), None)
        x["t"] = "hoy" if hoy else "fil" if fil(x) else "ces" if pa else "can" if joven(x) else ""
        if pa and (x["t"] in ("ces", "hoy")):
            x["de"] = pa["n"]
    # ya con las etiquetas puestas, el mismo club dos veces seguidas, una a continuación de la otra, va en una sola etapa
    # (Cancelo: Valencia 2014-2015 y 2015-2018), con las cifras sumadas, o la mayor si es la misma etapa repetida
    res: list[dict] = []
    for x in out:
        p = res[-1] if res else None
        if (p and p["n"] == x["n"] and p["h"] is not None and x["d"] is not None and x["d"] <= p["h"]
                and p["t"] in ("", "ces") and x["t"] in ("", "ces", "hoy")):
            igual = (p["d"], p["h"]) == (x["d"], x["h"])
            for k in ("pj", "gol"):
                a, b = p.get(k), x.get(k)
                p[k] = None if a is None and b is None else (max(a or 0, b or 0) if igual else (a or 0) + (b or 0))
            p["h"] = x["h"]
            if x["t"] == "hoy":
                p["t"], de = "hoy", x.get("de")
            else:
                p["t"] = p["t"] if p["t"] == x["t"] and p.get("de") == x.get("de") else ""
                de = p.get("de") if p["t"] == "ces" else None
            p.pop("de", None)
            if de:
                p["de"] = de
            continue
        res.append(x)
    return [{k: v for k, v in x.items() if k not in ("e", "_fp") and v not in (None, "", [])} for x in res]


def seleccion(B: dict) -> dict | None:
    """«Con la selección»: {p país, fl bandera, a absoluta {d, h, pj, gol, t}, i inferiores [{c, d, h, pj, gol, t}], o otras [{n, pj, gol}]}."""
    from . import banderas
    if B.get("wsel"):
        xs = [{"n": nombre_sel(x["e"]), "d": _anio(x.get("d")), "h": _anio(x.get("h")), "pj": x.get("pj"), "gol": x.get("gol")} for x in B["wsel"]]
    else:
        xs = [{"n": nombre_sel(x["e"]), "d": _anio(x.get("desde")), "h": None, "t": x.get("t") or []} for x in (B.get("sel") or [])]
    if not xs:
        return None
    cat = lambda n: (int(m[1]) if (m := _re.search(r"sub-(\d\d)", n)) else 23.5 if _re.search(r"olímpica", n, _re.I) else 99)
    pais = lambda n: _re.sub(r"\s+(sub-\d\d|olímpica)$", "", n, flags=_re.I)
    G: dict = {}
    for x in xs:
        if not _REG.search(x["n"]):
            G.setdefault(pais(x["n"]), []).append({**x, "k": cat(x["n"])})
    if not G:
        return None
    paises = []
    for p_, v in G.items():
        a = next((x for x in v if x["k"] == 99), None)
        paises.append((p_, a, sorted((x for x in v if x["k"] != 99), key=lambda x: x["k"]), sum(x.get("pj") or 0 for x in v)))
    paises.sort(key=lambda t: (t[1] is None, -((t[1] or {}).get("pj") or 0), -t[3]))
    p_, a, inf, _ = paises[0]
    limpio = lambda x: {k: v for k, v in x.items() if k in ("d", "h", "pj", "gol", "t") and v not in (None, "", [])}
    otros = [{"n": q if qa else ", ".join(x["n"] for x in qi), "pj": tot, "gol": sum(x.get("gol") or 0 for x in ([qa] if qa else []) + qi)}
             for q, qa, qi, tot in paises[1:]] + [{"n": x["n"], "pj": x.get("pj"), "gol": x.get("gol")} for x in xs if _REG.search(x["n"])]
    return {k: v for k, v in {"p": p_, "fl": banderas.emoji(p_), "a": limpio(a) if a else None,
            "i": [{"c": "Olímpica" if x["k"] == 23.5 else f"Sub-{x['k']}", **limpio(x)} for x in inf],
            "o": [{k: v for k, v in o.items() if v not in (None, "", 0) or k == "n"} for o in otros]}.items() if v}


def build(liga_actual: str, out_dir, fichas: set | None = None) -> int:
    """Escribe el JSON de los jugadores que han jugado esta temporada en `liga_actual`. Devuelve cuántos."""
    D = _cargar()
    if D.empty:
        return 0
    season = D[D.liga == liga_actual].season.max()
    actuales = D[(D.liga == liga_actual) & (D.season == season)]
    ids = set(actuales.player_id)
    D = D[D.player_id.isin(ids)].copy()
    D["tit"] = (D.starter == 1).astype(int)
    for c in COLS:
        D[c] = pd.to_numeric(D[c], errors="coerce").fillna(0)
    fichas = fichas or set()
    from .report import slug as _slug
    from .biografias import cargar as _bios
    bios = _bios()
    from . import crests as _cr
    con_ficha = set(actuales.team)                       # equipos con página en este panel
    sl = lambda t: _cr.tslug(t) if t in con_ficha else ""
    pj_eq = actuales.groupby("team").match_id.nunique().to_dict()
    out = {}
    for pid, g in D.sort_values("date").groupby("player_id"):
        g = g[g.minutes > 0]
        if g.empty:
            continue
        tray = []
        es_portero = puesto(g[g.starter == 1].pos) == "Portero" and "saves" in g.columns and "goalsConceded" in g.columns
        if es_portero:      # lo suyo son las paradas y los goles encajados, no los goles y los tiros
            g = g.assign(sv_=pd.to_numeric(g.saves, errors="coerce").fillna(0), gc_=pd.to_numeric(g.goalsConceded, errors="coerce").fillna(0))
            g["cs_"] = ((g.gc_ == 0) & (g.minutes >= 85)).astype(int)
        for (sea, liga, team), x in g.groupby(["season", "liga", "team"], sort=False):
            tray.append({"t": sea, "l": liga[0], "e": team, "c": _cid(team), **({"s": sl(team)} if sl(team) else {}), "pj": len(x), "ti": int(x.tit.sum()),
                         **{v: int(x[k].sum()) for k, v in COLS.items() if int(x[k].sum())},
                         **({"sv": int(x.sv_.sum()), "gc": int(x.gc_.sum()), "cs": int(x.cs_.sum())} if es_portero else {})})
        tray.sort(key=lambda r: (r["t"], r["e"]), reverse=True)
        ult = []
        for r in g.tail(6).iloc[::-1].itertuples():
            casa = r.team == r.home
            riv = r.away if casa else r.home
            gf, gc = (r.fthg, r.ftag) if casa else (r.ftag, r.fthg)
            slug = _slug(r.match_id)
            fi = (slug + "-final") if (slug + "-final") in fichas else ""
            ult.append({"f": f"{r.date:%Y-%m-%d}", "r": riv, "c": _cid(riv), **({"s": sl(riv)} if sl(riv) else {}), "cs": int(casa),
                        "res": (f"{int(gf)}-{int(gc)}" if gf == gf else ""), **({"fi": fi} if fi else {"m": r.match_id}),
                        "min": int(r.minutes), "tit": int(r.starter == 1), "gol": int(r.totalGoals), "asi": int(r.goalAssists),
                        "am": int(r.yellowCards), "ro": int(r.redCards),
                        **({"sv": int(r.sv_), "gc": int(r.gc_)} if es_portero else {})})
        ultimo = g.iloc[-1]
        out[pid] = {"n": ultimo.player, "e": ultimo.team, "c": _cid(ultimo.team), "l": ultimo.liga, "s": sl(ultimo.team),
                    "k": _cr.color(ultimo.team), "tm": int(pj_eq.get(ultimo.team, 0)),
                    "p": puesto(g[g.starter == 1].pos), "tr": tray, "ul": ult}
        b = bios.get(pid)
        if b:
            wd = b.get("wd") or {}
            clubes_wd = [{"e": c["e"], "c": _cid(c["e"]), **{k: c[k] for k in ("d", "h", "pj", "gol") if k in c}}
                         for c in wd.get("cl", []) if not c.get("sel")]
            sel_wd = [{"e": c["e"], **{k: c[k] for k in ("d", "h", "pj", "gol") if k in c}} for c in wd.get("cl", []) if c.get("sel")]
            out[pid]["b"] = {k: v for k, v in {
                "nac": " y ".join(wd["nac"]) if wd.get("nac") else b.get("nac"), "fn": b.get("fn"),
                "cm": wd.get("cm") or b.get("cm"), "kg": b.get("kg"),
                "lu": wd.get("lugar"), "pl": wd.get("pais_nac"), "wiki": wd.get("wiki"),
                "wcl": clubes_wd,                                   # trayectoria de Wikidata (con cantera, filiales y cesiones)
                "et": [] if clubes_wd else etapas(b.get("cl") or []),   # si no, la de ESPN
                "wsel": sel_wd, "sel": [] if sel_wd else (b.get("sel") or [])}.items() if v}
    from . import caras          # cara del jugador (foto libre de Wikimedia Commons), si la hay
    cred = caras.creditos()
    for pid in out:
        f = caras.data_uri(pid)
        if f:
            out[pid]["f"] = f
            c = cred.get(pid) or {}
            out[pid]["fc"] = " · ".join(x for x in (c.get("autor"), c.get("lic")) if x)
    from . import correcciones   # lo corregido a mano manda sobre ESPN y Wikidata
    for pid, c in correcciones.cargar().items():
        if pid in out:
            correcciones.aplicar(out[pid], c)
    esc: dict = {}   # escudos de los clubes de las trayectorias (van en el JSON: el panel solo trae los de LaLiga)
    for pid, rec in out.items():
        B = rec.get("b")
        if not B:
            continue
        try:
            rc = recorrido(B, rec["e"], B.get("fn"), esc) if (B.get("wcl") or B.get("et")) else []
            sx = seleccion(B)
        except Exception as ex:
            print(f"[aviso] trayectoria de {rec.get('n')}: {ex}")
            continue
        for k in ("wcl", "et", "wsel", "sel"):
            B.pop(k, None)
        if rc:
            B["rc"] = rc
        if sx:
            B["sx"] = sx
    try:   # cómo marca, mapa de tiros y comparador de la ficha (fichas_extra.py, bocetos del 10/12/2026)
        from . import fichas_extra
        fichas_extra.jugadores_extra(out, LIGAS[liga_actual], season)
    except Exception as ex:
        print(f"[aviso] fichas de jugador, datos de los bloques nuevos: {ex}")
    from pathlib import Path
    od = Path(out_dir) / "jugadores"
    od.mkdir(parents=True, exist_ok=True)
    (od / f"{season}.json").write_text(json.dumps({"temporada": season, "j": out, "cr": esc}, ensure_ascii=False, separators=(",", ":")),
                                       encoding="utf-8")
    return len(out)


def ids_por_nombre(team: str, season: str | None = None) -> dict:
    """{nombre: id} de los jugadores de un equipo (para enlazar sus nombres a la ficha)."""
    path = config.DB_PATH
    with sqlite3.connect(path) as con:
        q = pd.read_sql("SELECT DISTINCT player, player_id FROM player_stats WHERE team=?" +
                        (" AND match_id LIKE ?" if season else ""), con, params=(team, f"{season}%") if season else (team,))
    return {r.player: str(r.player_id) for r in q.itertuples()}


VISOR_JS = r"""
<script>
(() => {
  // Ficha de jugador: se carga jugadores/<temporada>.json solo al abrir una (#j/<id>)
  let datos = null;
  const cargar = () => datos = datos || fetch("jugadores/" + window.LAB_TEMPORADA + ".json").then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(d => {   // escudos de los clubes de las trayectorias (los de fuera de LaLiga no vienen en la página)
      if (d.cr) { const st = document.createElement("style"); st.textContent = Object.entries(d.cr).map(([k, v]) => `.crx-${k}{background-image:url(${v})}`).join(""); document.head.appendChild(st); }
      return d; });
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const cr = (c, s) => c ? `<i class="cr crx crx-${c}" style="--s:${s}px" aria-hidden="true"></i>` : "";
  const fd = d => { const [y, m, dd] = d.split("-"); return `${dd}/${m}/${y.slice(2)}`; };
  const pn = (n, uno, varios) => `${n} ${n === 1 ? uno : varios}`;
  document.addEventListener("toggle", async ev => {
    const d = ev.target;
    if (!d.matches || !d.matches("details.plc") || !d.open || d.dataset.caras) return;
    d.dataset.caras = "1";
    try {
      const J = (await cargar()).j;
      d.querySelectorAll(".cara[data-p]").forEach(el => { const x = J[el.dataset.p]; if (x && x.f) { el.style.backgroundImage = `url(${x.f})`; el.title = "Foto: " + (x.fc || "Wikimedia Commons"); } });
    } catch (e) {}
  }, true);
  // fichas de equipo: las caras de la plantilla se cargan al abrir el equipo
  async function carasEquipo() {
    const id = (location.hash || "").slice(1);
    if (!id.startsWith("t-")) return;
    const sec = document.getElementById(id);
    if (!sec || sec.dataset.caras) return;
    sec.dataset.caras = "1";
    try {
      const J = (await cargar()).j;
      sec.querySelectorAll(".cara[data-p]").forEach(el => { const x = J[el.dataset.p]; if (x && x.f) { el.style.backgroundImage = `url(${x.f})`; el.title = "Foto: " + (x.fc || "Wikimedia Commons"); } });
    } catch (e) {}
  }
  window.addEventListener("hashchange", carasEquipo);
  setTimeout(carasEquipo, 400);
  async function open(id, host) {
    host.innerHTML = "<p class='note'>Cargando la ficha…</p>";
    let J;
    try { J = (await cargar()).j[id]; } catch (e) { host.innerHTML = "<p class='note'>No se pudo cargar la ficha.</p>"; return; }
    if (!J) { host.innerHTML = "<p class='note'>No tenemos datos de este jugador.</p>"; return; }
    const act = J.tr.filter(r => r.t === J.tr[0].t);
    const K = ["pj", "ti", "min", "gol", "asi", "tir", "am", "ro", "sv", "gc", "cs"];
    const GK = J.p === "Portero" && J.tr.some(r => r.sv != null);
    J.tr.forEach(r => K.forEach(k => { r[k] = r[k] || 0; }));
    const LIGA = {P: "Primera", S: "Segunda"};
    const s = act.reduce((a, r) => { for (const k of K) a[k] = (a[k] || 0) + r[k]; return a; }, {});
    const tot = J.tr.reduce((a, r) => { for (const k of ["pj", "gol", "asi", "gc", "cs"]) a[k] = (a[k] || 0) + r[k]; return a; }, {});
    const equipos = [...new Set(J.tr.map(r => r.e))];
    const kp = (l, v, sub) => `<div class="kp1"><span class="kp-l">${l}</span><b>${v}</b>${sub ? `<small>${sub}</small>` : ""}</div>`;
    const p90 = (x, m) => m >= 270 ? (90 * x / m).toFixed(2).replace(".", ",") + " por 90'" : "";
    const filas = J.tr.map(r => `<tr><td class="l">${esc(r.t)}</td><td class="l tm-r">${cr(r.c, 18)}${esc(r.e)}</td><td class="l">${esc(LIGA[r.l] || r.l)}</td>
      <td>${r.pj}</td><td>${r.ti}</td><td>${r.min.toLocaleString("es-ES")}</td><td><b>${r.gol}</b></td><td>${r.asi}</td><td>${r.tir}</td>
      <td>${r.am}${r.ro ? ` · ${r.ro} R` : ""}</td></tr>`).join("");
    const ult = J.ul.map(u => `<tr><td class="l">${fd(u.f)}</td><td class="l tm-r">${u.cs ? "vs" : "en"} ${cr(u.c, 18)}${esc(u.r)}</td>
      <td>${u.fi ? `<a href="#${u.fi}">${esc(u.res)}</a>` : `<a href="#a/${encodeURIComponent(u.m)}">${esc(u.res)}</a>`}</td>
      <td>${u.min}'${u.tit ? "" : ' <span class="w-l">(suplente)</span><span class="w-s">sup.</span>'}</td><td>${u.gol ? "⚽".repeat(Math.min(u.gol, 4)) : ""}${u.asi ? ` ${u.asi} asist.` : ""}</td>
      <td>${u.am ? "🟨" : ""}${u.ro ? "🟥" : ""}</td></tr>`).join("");
    const B = J.b || {};
    const edad = B.fn ? Math.floor((Date.now() - new Date(B.fn + "T12:00:00")) / 31557600000) : null;
    const fdl = d => { const [y, m, dd] = d.split("-"); return `${+dd}/${+m}/${y}`; };
    const RC = B.rc || [], SX = B.sx || null;   // «De dónde viene» y «Con la selección» (jugadores.recorrido y jugadores.seleccion)
    const antes = [...new Map(RC.filter(x => x.t !== "hoy" && x.t !== "fil" && x.t !== "can").map(x => [x.n, x])).values()];   // sin repetir clubes
    const cifras = (pj, gol) => [pj ? pn(pj, "partido", "partidos") : "", !GK && gol ? pn(gol, "gol", "goles") : ""].filter(Boolean).join(" y ");
    const resumen = [
      `${esc(J.n)} juega en el ${esc(J.e)}${J.p ? ", sobre todo como " + esc(J.p.toLowerCase()) : ""}.`,
      (B.lu || B.fn) ? `Nació${B.lu ? ` en ${esc(B.lu)}${B.pl && B.pl !== B.lu ? ` (${esc(B.pl)})` : ""}` : ""}${B.fn ? ` el ${fdl(B.fn)}` : ""}${edad ? ` y tiene ${edad} años` : ""}.` : "",
      B.nac ? `Nacionalidad${/ y /.test(B.nac) ? "es" : ""}: ${esc(B.nac)}${B.cm ? ` · ${B.cm} cm` : ""}.` : "",
      antes.length ? `Antes jugó en ${antes.slice(-5).map(x => esc(x.n) + ((x.lg || [])[0] && !/Primera|Segunda/.test(x.lg[0]) ? ` (${esc(x.lg[0])})` : "")).join(", ")}.` : "",
      SX && SX.a ? `Internacional absoluto con ${esc(SX.p)}${SX.a.pj ? ` (${cifras(SX.a.pj, SX.a.gol)})` : (SX.a.t || []).length ? ` (${SX.a.t.map(esc).join(", ")})` : ""}.`
        : SX && SX.i ? `Ha jugado con las inferiores de ${esc(SX.p)} (${SX.i.map(x => x.c.toLowerCase()).join(", ")}).` : "",
      GK ? `Esta temporada: ${s.pj} partidos (${s.ti} de titular) y ${s.min.toLocaleString("es-ES")} minutos, con ${pn(s.sv, "parada", "paradas")}, ${pn(s.gc, "gol encajado", "goles encajados")} y ${pn(s.cs, "portería a cero", "porterías a cero")}.`
         : `Esta temporada: ${s.pj} partidos (${s.ti} de titular) y ${s.min.toLocaleString("es-ES")} minutos, con ${s.gol} gol${s.gol === 1 ? "" : "es"} y ${s.asi} asistencia${s.asi === 1 ? "" : "s"}.`,
      J.tr.length > act.length ? `En Primera y Segunda (desde 2015): ${tot.pj} partidos, ${GK ? `${tot.gc} goles encajados y ${pn(tot.cs, "portería a cero", "porterías a cero")}` : `${tot.gol} goles y ${tot.asi} asistencias`}${equipos.length > 1 ? `, en ${equipos.length} equipos (${equipos.map(esc).join(", ")})` : ""}.` : "",
    ].filter(Boolean);
    const tl = (e_, s_, c, px) => s_ ? `<a class="jp-tl" href="#${s_}">${cr(c, px)}${esc(e_)}</a>` : `<span class="jp-tl">${cr(c, px)}${esc(e_)}</span>`;
    const pct = J.tm ? Math.min(100, Math.round(100 * s.min / (J.tm * 90))) : null;
    const anillo = pct == null ? "" : `<div class="jp-ring" title="${s.min.toLocaleString("es-ES")} minutos de ${(J.tm * 90).toLocaleString("es-ES")} posibles">
      <svg viewBox="0 0 120 120" aria-hidden="true"><circle cx="60" cy="60" r="50" class="jp-r0"/><circle cx="60" cy="60" r="50" class="jp-r1" pathLength="100" stroke-dasharray="${pct} 100"/></svg>
      <b>${pct}<small>%</small></b><span>de los minutos de su equipo</span></div>`;
    const chips = [J.p, edad ? edad + " años" : "", B.nac, B.cm ? (B.cm / 100).toFixed(2).replace(".", ",") + " m" : "", B.lu ? "Nacido en " + B.lu : ""].filter(Boolean);
    const kpi = (l, v, sub) => `<div class="jp-k1"><b>${v}</b><span>${l}</span>${sub ? `<small>${sub}</small>` : ""}</div>`;
    const maxMin = Math.max(1, ...J.tr.map(r => r.min));
    const temporadas = J.tr.map(r => `<li class="jp-s"><span class="jp-st">${esc(r.t)}</span>${tl(r.e, r.s, r.c, 20)}<span class="jp-lg">${esc(LIGA[r.l] || r.l)}</span>
      <span class="jp-bar" title="${r.min.toLocaleString("es-ES")} minutos"><i style="width:${Math.max(2, 100 * r.min / maxMin).toFixed(0)}%"></i></span>
      <span class="jp-nums"><span><b>${r.pj}</b> PJ</span><span><b>${r.min.toLocaleString("es-ES")}</b> min</span>${GK ? `<span><b>${r.sv}</b> paradas</span><span><b>${r.gc}</b> encajados</span><span><b>${r.cs}</b> a cero</span>` : `<span><b>${r.gol}</b> ${r.gol === 1 ? "gol" : "goles"}</span><span><b>${r.asi}</b> asist.</span>`}<span><b>${r.am}</b> 🟨${r.ro ? ` <b>${r.ro}</b> 🟥` : ""}</span></span></li>`).join("");
    const partidos = J.ul.map(u => { const [gf, gc] = String(u.res).split("-").map(Number); const g = gf > gc ? "g" : gf < gc ? "p" : "e";
      return `<a class="jp-m jp-m-${g}" href="#${u.fi || "a/" + encodeURIComponent(u.m)}"><span class="jp-mf">${fd(u.f)} · ${u.cs ? "en casa" : "fuera"}</span>
      <span class="jp-mr">${cr(u.c, 30)}<b>${esc(u.r)}</b></span><span class="jp-ms">${esc(u.res)}</span>
      <span class="jp-bar" title="${u.min} minutos"><i style="width:${Math.min(100, 100 * u.min / 90).toFixed(0)}%"></i></span>
      <span class="jp-mm">${u.min}' ${u.tit ? "de titular" : "saliendo del banquillo"}</span>
      <span class="jp-mi">${GK && u.sv != null ? `<em>${pn(u.sv, "parada", "paradas")}${u.gc === 0 && u.min >= 85 ? " · a cero" : ""}</em>` : ""}${u.gol ? "⚽".repeat(Math.min(u.gol, 4)) : ""}${u.asi ? ` <em>${u.asi} asist.</em>` : ""}${u.am ? " 🟨" : ""}${u.ro ? " 🟥" : ""}</span></a>`; }).join("");
    // «De dónde viene», formato «Recorrido» (boceto B, 10/12/2026): del club de ahora hacia atrás, con los años en grande, partidos y
    // goles con barra; las cesiones, metidas hacia dentro. Sin escudo, una placa con las siglas del club.
    const mxPj = Math.max(1, ...RC.map(x => x.pj || 0));
    const escR = (x, px) => x.c ? `<i class="cr crx crx-${x.c}" style="--s:${px}px" aria-hidden="true"></i>` : `<span class="jp-bdg" style="--s:${px}px" aria-hidden="true"><b>${esc(x.sg || "")}</b></span>`;
    const ETQ = {hoy: "Ahora", ces: "Cesión", fil: "Filial", can: "Cantera"};
    const pasos = RC.slice().reverse().map((x, i) => `<li class="jp-rc${x.t ? " jp-rc-" + x.t : ""}" style="--i:${i}"><div class="jp-rc-y"><b>${x.d ?? ""}</b><span>${x.t === "hoy" ? "hoy" : x.h && x.h !== x.d ? x.h : ""}</span></div>
      <div class="jp-rc-c">${escR(x, x.t === "hoy" ? 52 : 40)}<div class="jp-rc-t"><p class="jp-rc-n"><b>${esc(x.n)}</b>${x.t ? `<em class="jp-tag jp-tag-${x.t}">${ETQ[x.t]}</em>` : ""}</p>
      ${x.de ? `<p class="jp-rc-s">Cedido por el ${esc(x.de)}</p>` : (x.lg || []).length ? `<p class="jp-rc-s">${x.lg.map(esc).join(" · ")}</p>` : ""}
      ${x.pj ? `<p class="jp-rc-k"><span><b>${x.pj}</b> ${x.pj === 1 ? "partido" : "partidos"}</span>${!GK && x.gol ? `<span><b>${x.gol}</b> ${x.gol === 1 ? "gol" : "goles"}</span>` : ""}</p><i class="jp-rc-bar" style="--w:${(x.pj / mxPj).toFixed(3)}"></i>`
        : x.t === "can" ? `<p class="jp-rc-s">En las categorías inferiores</p>` : x.t === "fil" ? `<p class="jp-rc-s">En el filial</p>` : ""}</div></div></li>`).join("");
    // «Con la selección»: bloque azul marino con la bandera, partidos y goles en grande y la escalera de las inferiores
    const sxA = SX && SX.a, sxI = (SX && SX.i) || [];
    const per = a => a.d ? (a.h ? (a.h === a.d ? `En ${a.d}` : `De ${a.d} a ${a.h}`) : `Desde ${a.d}`) : "";
    const seleccion = SX ? `<section class="axc"><header class="axc-h"><h3>Con la selección</h3></header>
      <div class="jp-sx"><div class="jp-sx-h">${SX.fl ? `<span class="flag jp-sx-fl" role="img" aria-label="${esc(SX.p)}">${SX.fl}</span>` : ""}<div><small>${sxA ? "Internacional absoluto" : "Internacional en categorías inferiores"}</small><b>${esc(SX.p)}</b>${sxA && per(sxA) ? `<span>${per(sxA)}</span>` : ""}</div></div>
      ${sxA && sxA.pj ? `<div class="jp-sx-k"><div><b>${sxA.pj}</b><span>${sxA.pj === 1 ? "partido" : "partidos"}</span></div>${GK ? "" : `<div><b>${sxA.gol || 0}</b><span>${sxA.gol === 1 ? "gol" : "goles"}</span></div>`}</div>` : ""}
      ${sxA && !sxA.pj && (sxA.t || []).length ? `<p class="jp-sx-t">${sxA.t.map(esc).join(" · ")}</p>` : ""}
      ${sxI.length ? `<div class="jp-sx-i"><p>${sxA ? "Antes, en las inferiores" : "Sus categorías"}</p><ol class="jp-esc">${sxI.map((x, i) => `<li style="--h:${i}"><b>${esc(x.c)}</b><span>${x.pj ? pn(x.pj, "partido", "partidos") : (x.t || []).length ? x.t.map(esc).join(", ") : per(x) || "–"}${!GK && x.gol ? ` · ${pn(x.gol, "gol", "goles")}` : ""}</span></li>`).join("")}${sxA ? `<li class="jp-esc-a" style="--h:${sxI.length}"><b>Absoluta</b><span>${sxA.pj ? pn(sxA.pj, "partido", "partidos") : per(sxA)}</span></li>` : ""}</ol></div>` : ""}
      ${(SX.o || []).length ? `<p class="jp-sx-o">También: ${SX.o.map(o => esc(o.n) + (o.pj ? ` (${cifras(o.pj, o.gol)})` : "")).join("; ")}.</p>` : ""}</div></section>` : "";
    host.innerHTML = `<a class="back" href="#v-equipos" onclick="history.back(); return false;">← Volver</a>
      <header class="jp-h" style="--c:${esc(J.k || "#f0b23e")}">
        ${J.s ? `<a class="jp-ph" href="#${J.s}" title="Ver el ${esc(J.e)}" aria-label="Ver el ${esc(J.e)}">` : `<div class="jp-ph">`}${J.f ? `<img src="${J.f}" width="150" height="150" alt="" title="Foto: ${esc(J.fc || "Wikimedia Commons")}">` : cr(J.c, 110)}${J.s ? "</a>" : "</div>"}
        <div class="jp-id"><p class="jp-eq">${tl(J.e, J.s, J.c, 22)}<span>${esc(J.l)}</span></p><h2 class="jp-n">${esc(J.n)}</h2>
          <p class="jp-ch">${chips.map(c => `<span>${esc(c)}</span>`).join("")}</p></div>${anillo}</header>
      <div class="jp-kp">${kpi("Partidos", s.pj, s.ti + " de titular")}${kpi("Minutos", s.min.toLocaleString("es-ES"), "")}${GK
        ? kpi("Paradas", s.sv, p90(s.sv, s.min)) + kpi("Goles encajados", s.gc, p90(s.gc, s.min)) + kpi("Tiros parados", (s.sv + s.gc) ? Math.round(100 * s.sv / (s.sv + s.gc)) + " %" : "–", (s.sv + s.gc) ? `de ${s.sv + s.gc} a puerta` : "") + kpi("Porterías a cero", s.cs, "")
        : kpi("Goles", s.gol, p90(s.gol, s.min)) + kpi("Asistencias", s.asi, p90(s.asi, s.min)) + kpi("Tiros", s.tir, p90(s.tir, s.min)) + kpi("Tarjetas", s.am + (s.ro ? " · " + s.ro + " R" : ""), "")}</div>
      <div class="ax">
      <section class="axc ax-hero"><header class="axc-h"><h3>El jugador en 30 segundos</h3></header><ul class="ax-bul">${resumen.map(x => `<li>${x}</li>`).join("")}</ul></section>
      ${partidos ? `<section class="axc"><header class="axc-h"><h3>Sus últimos partidos</h3></header><div class="jp-ms-g">${partidos}</div></section>` : ""}
      ${RC.length ? `<section class="axc"><header class="axc-h"><h3>De dónde viene</h3></header><ol class="jp-rcs">${pasos}</ol>
        ${!B.mano && RC.some(x => x.lg) ? `<p class="note">Las temporadas más antiguas pueden faltar.</p>` : ""}</section>` : ""}
      ${seleccion}
      <section class="axc"><header class="axc-h"><h3>En Primera y Segunda, temporada a temporada</h3></header><ol class="jp-ss">${temporadas}</ol>
        <p class="note">La barra son los minutos de cada temporada. Primera desde 2015-16 y Segunda desde 2021-22 (lo que hay en nuestras fuentes).</p></section></div>`;
    if (window.LabFx) window.LabFx.jugador(id, J, host, cargar);   // cómo marca, mapa de tiros y comparador (fichas_extra.py)
  }
  window.LabPlayer = {open};
})();
</script>
"""
