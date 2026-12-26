"""Ficha de cada jugador: su trayectoria en Primera (desde 2015-16) y Segunda (desde 2021-22) (equipos, temporadas, partidos, minutos,
goles, asistencias, tiros, tarjetas) y sus últimos partidos. Con las estadísticas de ESPN partido a partido que ya
guarda el Laboratorio: no se descarga nada nuevo. Se escribe en reports/[segunda/]jugadores/<temporada>.json y el
panel lo carga solo al abrir una ficha (#j/<id>)."""
from __future__ import annotations

import hashlib
import json
import re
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


_VISTOS: dict = {}      # id del escudo → club, para no dejar ninguno sin su imagen al guardar las fichas


def _cid(team: str) -> str:
    """Clase del escudo en el panel (la misma que pone crests.img)."""
    cid = hashlib.md5(team.encode()).hexdigest()[:8]
    _VISTOS[cid] = team
    return cid


def _cargar() -> pd.DataFrame:
    from .nombres import un_nombre
    partes = []
    for liga, path in LIGAS.items():
        if not path.exists():
            continue
        with sqlite3.connect(path) as con:
            ps = un_nombre(pd.read_sql("SELECT * FROM player_stats", con))      # un nombre por jugador, liga a liga
            m = pd.read_sql("SELECT match_id, season, date, home, away, fthg, ftag, hst, ast FROM matches", con)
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
_LIMPIO = {"Athletic Club Sparta Praga": "Sparta de Praga", "AC Sparta Praga": "Sparta de Praga", "AC Sparta Praha": "Sparta de Praga",
           "Football Club de Metz": "Metz", "de Metz": "Metz", "Racing de Ferrol": "Racing Ferrol", "Racing Club de Lens": "Lens",
           "Racing Club de Montevideo": "Racing de Montevideo", "Club de Foot Montréal": "CF Montréal",
           "S.L. Benfica B": "Benfica B", "F. C. Bayern Múnich": "Bayern de Múnich", "Lille Olympique Sporting Club": "Lille",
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
           "Villarreal \"Juvenil\"": "Villarreal (juvenil)", "Numancia de Soria": "Numancia", "Numancia de Soria B": "Numancia B",
           # nombres legales de fuera, con el que se usa en español (11/12/2026: «Fenerbahçe Spor Kulübü», «Sport Lisboa e Benfica»)
           "Sport Lisboa e Benfica": "Benfica", "Fútbol Club Oporto": "Oporto", "Futebol Clube do Porto": "Oporto", "FC Porto": "Oporto",
           "Sporting Clube de Portugal": "Sporting de Portugal", "Fenerbahçe Spor Kulübü": "Fenerbahçe", "Fenerbahce": "Fenerbahçe",
           "Galatasaray Spor Kulübü": "Galatasaray", "Beşiktaş Jimnastik Kulübü": "Beşiktaş", "Antalyaspor Kulübü": "Antalyaspor",
           "Tottenham Hotspur": "Tottenham", "West Ham United": "West Ham", "Associazione ChievoVerona": "Chievo", "Olympique de Lyon": "Lyon",
           "Club Brujas": "Brujas", "K.A.S. Eupen": "Eupen", "Club Atlas de Guadalajara": "Atlas", "Club Bolívar": "Bolívar",
           "Federación Mexicana de Fútbol": "Selección de México", "Club Atlético de Ceuta": "Atlético de Ceuta",
           "Cultural y Deportiva Leonesa": "Cultural Leonesa", "Club Gimnàstic de Tarragona": "Nàstic", "Racing Club de Ferrol": "Racing Ferrol",
           "Real Unión Club": "Real Unión", "Arenas Club de Getxo": "Arenas de Getxo", "Sociedad Cultural Deportiva Durango": "Durango",
           "Unió Esportiva Cornellá": "Cornellà", "Unió Esportiva Cornellà": "Cornellà", "Extremadura UD": "Extremadura",
           "Club Recreativo Granada": "Recreativo Granada", "Gernika Club": "Gernika", "Sestao River Club": "Sestao River",
           "Real Zaragoza": "Real Zaragoza",
           # 22/12/2026: los que quedaban con el nombre legal. El de Suazo es Colo-Colo, el de Chile
           "Colo Colo de Futebol e Regatas": "Colo-Colo", "Clube de Regatas do Flamengo": "Flamengo", "Sociedade Esportiva Palmeiras": "Palmeiras",
           "Sport Club Corinthians Paulista": "Corinthians", "Sport Club Internacional": "Internacional", "Coritiba Foot Ball Club": "Coritiba",
           "Club Social y Deportivo Defensa y Justicia": "Defensa y Justicia", "Club Estudiantes de La Plata": "Estudiantes de La Plata",
           "Asociación Atlética Argentinos Juniors": "Argentinos Juniors", "Defensor Sporting Club": "Defensor Sporting", "Monagas Sport Club": "Monagas",
           "Llaneros S.A": "Llaneros", "Club Santos Laguna": "Santos Laguna", "Club Tijuana": "Tijuana", "Orlando City Soccer Club": "Orlando City",
           "Clube Desportivo Primeiro de Agosto": "Primeiro de Agosto", "Association de la Jeunesse Auxerroise": "Auxerre", "AJ Auxerre": "Auxerre",
           "Amiens Sporting Club": "Amiens", "Le Havre Athletic Club Association": "Le Havre", "Le Havre AC": "Le Havre", "Angers SCO": "Angers",
           "Stade Malherbe Caen": "Caen", "Stade Rennais FC B": "Rennes B", "Stade Rennais": "Rennes", "OGC Niza": "Niza", "OGC Nice II": "Niza B",
           "Girondins de Burdeos": "Burdeos", "Girondins de Bordeaux II": "Burdeos B", "Istres Ouest Provence": "Istres",
           "F. K. Partizan Belgrado": "Partizán", "Estrella Roja de Belgrado": "Estrella Roja", "FK Shajtar Donetsk": "Shajtar Donetsk",
           "FK Rabotnički": "Rabotnički", "FK Sarajevo": "Sarajevo", "Fudbalski Klub Velež Mostar": "Velež Mostar", "Dnipro Dnipropetrovsk": "Dnipro",
           "Istra 1961": "Istra", "Olimpija de Liubliana": "Olimpija", "RFC Seraing": "Seraing", "Royal Excel Mouscron": "Mouscron",
           "Royale Union Saint-Gilloise": "Union Saint-Gilloise", "Racing White Daring Molenbeek": "Molenbeek", "Unione Sampdoria": "Sampdoria",
           "Como 1907": "Como", "Livorno 1915": "Livorno", "Pistoiese 1921": "Pistoiese", "Reggina 1914": "Reggina", "Varese 1910": "Varese",
           "Pergocrema 1932": "Pergocrema", "TSV Eintracht Braunschweig": "Eintracht Braunschweig", "Sportvereinigung Ried": "Ried",
           "Vitória de Guimaraes": "Vitória de Guimarães", "Associació Esportiva Prat": "Prat", "Associaciò Granollers Esportiva": "Granollers",
           "Club Polideportivo Ejido": "Poli Ejido", "Unión Balompédica Conquense": "Conquense", "Unión Popular de Langreo": "Langreo",
           "Peña Deportiva Santa Eulalia": "Peña Deportiva", "Club Marino de Luanco": "Marino de Luanco", "Club Gimnàstic de Manresa": "Manresa",
           "Tianjin Jinmen Tiger": "Tianjin", "Mouloudia Club d'Alger": "MC Argel", "Wolverhampton Wanderers": "Wolverhampton",
           "Brighton & Hove Albion": "Brighton", "Preston North End": "Preston", "Real Betis (cantera)": "Real Betis (cantera)"}
_SIG = {"Manchester City": "MCI", "Manchester United": "MUN", "Borussia Dortmund": "BVB", "Saint-Étienne": "ASSE", "PSG": "PSG", "Marsella": "OM",
        "Bayern de Múnich": "FCB", "River Plate": "RIV", "Boca Juniors": "BOC",
        "Sporting de Portugal": "SCP"}
# palabras que no distinguen a un club (las siglas salen de la que sí: «Unió Esportiva Olot» → OLO, no UNI)
_GENW = _re.compile(r"^(real|club|sporting|olympique|stade|sport|clube|atl[eé]tico|uni[oó]n?|uni[aã]o|deportivo|deportiva|esportiva|esportiu|"
                    r"desportivo|sociedad|cultural|centre|d'esports|esports|agrupaci[oó]n|balompi[eé]|f[uú]tbol|futbol|football|futebol|spor|"
                    r"kul[uü]b[uü]|associazione|societ[aà]|sportiva|unione|polideportivo|social|ad|cd|ud|sd|ce|rc|rcd|ca|de|del|la|el|fc|cf|ss|ssc|as|ac|b|c|ii)$", _re.I)
# lo legal que sobra en un nombre de club: «Watford Football Club» → Watford, «Getafe Club de Fútbol» → Getafe
_PRE = _re.compile(r"^(Unió Esportiva|Club Esportiu|Centre d'Esports|Club Deportivo|Clube Deportivo|Club Atlético|Sociedad Deportiva|Unión Deportiva|"
                   r"Agrupación Deportiva|Fútbol Club|Futbol Club|Football Club|Associazione Sportiva|Società Sportiva|Unione Sportiva|Futebol Clube)\s+"
                   r"(?!de\b|del\b|d')(?=\S)")
_SUF = _re.compile(r"\s+(Club de Fútbol|Club de Futbol|Fútbol Club|Futbol Club|Football Club|Futebol Clube|Spor Kulübü|Kulübü|Unión Deportiva|"
                   r"Balompié|Futbol Taldea|Calcio|FC|CF|F\.C\.?|S\.A\.D\.?|SAD|Ballklub|AFC)$")
_FIL = _re.compile(r'\s+(B|C|"C"|II|"A"|"B")$|\s+(Promesas|Mestalla|Castilla|Atlètic|Vetusta|Fortuna|Ilicitano|Atlético|Atlético Club|cantera)$'
                   r'|\bJuvenil\b|Reserves and Academy|^(Bilbao Athletic|Basconia)$|^Training Center')
_REG = _re.compile(r"Euskadi|Cataluña|Galicia|Andalucía|País Vasco|Canarias|Asturias")
_EN = {"Martinique": "Martinica", "Turkey": "Turquía", "United States": "Estados Unidos", "Georgia": "Georgia", "British Virgin Islands": "Islas Vírgenes Británicas",
       "England": "Inglaterra", "France": "Francia", "Germany": "Alemania", "Netherlands": "Países Bajos", "Belgium": "Bélgica",
       "Spain": "España", "Portugal": "Portugal", "Brazil": "Brasil", "Argentina": "Argentina", "Italy": "Italia", "Morocco": "Marruecos",
       "Scotland": "Escocia", "Wales": "Gales", "Republic of Ireland": "Irlanda", "Northern Ireland": "Irlanda del Norte",
       "Switzerland": "Suiza", "Austria": "Austria", "Denmark": "Dinamarca", "Sweden": "Suecia", "Norway": "Noruega",
       "Poland": "Polonia", "Croatia": "Croacia", "Serbia": "Serbia", "Romania": "Rumanía", "Ukraine": "Ucrania", "Greece": "Grecia",
       "Japan": "Japón", "South Korea": "Corea del Sur", "Mexico": "México", "Colombia": "Colombia", "Uruguay": "Uruguay",
       "Ivory Coast": "Costa de Marfil", "Cameroon": "Camerún", "Senegal": "Senegal", "Nigeria": "Nigeria", "Ghana": "Ghana",
       "Algeria": "Argelia", "Tunisia": "Túnez", "Egypt": "Egipto", "Czech Republic": "Chequia", "Slovakia": "Eslovaquia",
       "Slovenia": "Eslovenia", "Hungary": "Hungría", "Finland": "Finlandia", "Iceland": "Islandia", "Canada": "Canadá"}


import functools as _ft


@_ft.lru_cache(maxsize=None)
def _laliga(e: str) -> str | None:
    """El equipo de nuestra base (como lo llama el Laboratorio: «Sevilla», «Sporting Gijón») si el nombre es el de un club
    de LaLiga; si no, None. Un filial no es su primer equipo («Barcelona Atlètic» no es el Barcelona)."""
    from .crests import _canon_seguro
    from .wikidata import CLUBES
    from . import nombres as N
    t = CLUBES.get(e, e)
    try:
        r = _canon_seguro(t)
    except Exception:
        r = None
    return r if r and (r in N.OFICIAL or r in N.CORTO or r == t) and not _FIL.search(t) else None


@_ft.lru_cache(maxsize=None)
def _limpio(e: str) -> str:
    """Sin lo legal: «Watford Football Club» → Watford, «Unió Esportiva Olot» → Olot."""
    e = str(e).strip()
    if e in _LIMPIO:
        return _LIMPIO[e]
    m = _re.match(r"^[Ss]elección (?:absoluta )?de fútbol de (.+)$", e)
    if m:
        return f"Selección de {m[1]}"
    from .wikidata import club as _wclub
    x = _wclub(e)                       # «… "B"» → «… B» y lo legal de los de aquí
    x = _LIMPIO.get(x, x)
    x = _re.sub(r"^(S\.L\.|A\.S\.|A\.C\.|F\. ?C\.|FC|F\.K\.|NK|KAA|KRC|GNK|AFC|U\.S\.|SC|CD|UD|SD|RCD|AD|CE)\s+(?=\S)", "", x)
    x = _PRE.sub("", x)
    x = _SUF.sub("", x).strip(" .,-")
    from . import nombres as N           # los de fuera que ESPN da en inglés («Bayern Munich», «Napoli»)
    x = getattr(N, "EXTRANJEROS", {}).get(x, x)
    return _LIMPIO.get(x, x) or e


@_ft.lru_cache(maxsize=None)
def nombre_club(e: str) -> str:
    """Nombre del club en las fichas: los de LaLiga, con el que usa LaLiga («Sevilla FC», «Getafe CF», nombres.oficial);
    los de fuera, con el común en español («Benfica», «Watford», «Fenerbahçe»), nunca el legal entero."""
    from . import nombres as N
    x = _limpio(e)
    t = _laliga(x) or _laliga(str(e).strip())
    return N.oficial(t) if t else x


@_ft.lru_cache(maxsize=None)
def nombre_hablado(e: str) -> str:
    """Como se dice en un texto («Antes jugó en el Barça»): el corto de LaLiga o el común."""
    from . import nombres as N
    x = _limpio(e)
    t = _laliga(x) or _laliga(str(e).strip())
    return N.corto(t) if t else x


def nombre_sel(e: str) -> str:
    """«Masculina de fútbol sub-19 de España» -> «España sub-19»; «Turkey national under-16 football team» -> «Turquía sub-16»."""
    e = str(e).strip()
    m = _re.match(r"^Masculina de fútbol (sub-\d\d) de (.+)$", e)
    if m:
        return f"{m[2]} {m[1]}"
    # «Selección de fútbol Sub20 de Colombia», «Sub-20 de Colombia» → «Colombia sub-20»
    m = _re.match(r"^(?:[Ss]elecci[oó]n (?:de f[uú]tbol )?)?[Ss]ub-?(\d\d) (?:de |del )?(.+)$", e)
    if m:
        return f"{_EN.get(m[2], m[2])} sub-{m[1]}"
    # «Selección de Fútbol de Brasil», «Fútbol de Brasil» → «Brasil»
    m = _re.match(r"^(?:[Ss]elecci[oó]n (?:absoluta )?(?:de )?)?[Ff][uú]tbol (?:de |del )(.+)$", e)
    if m:
        return _EN.get(m[1], m[1])
    m = _re.match(r"^(.+?) (?:men's )?national under-(\d\d) (?:football|soccer) team$", e)
    if m:
        return f"{_EN.get(m[1], m[1])} sub-{m[2]}"
    m = _re.match(r"^(.+?) (?:men's )?national (?:football|soccer) team$", e)
    return _EN.get(m[1], m[1]) if m else _EN.get(e, e)


_GENT = {"España": "español", "Francia": "francés", "Portugal": "portugués", "Brasil": "brasileño", "Argentina": "argentino",
         "Uruguay": "uruguayo", "Marruecos": "marroquí", "Ghana": "ghanés", "Senegal": "senegalés", "Nigeria": "nigeriano",
         "Camerún": "camerunés", "Costa de Marfil": "marfileño", "Malí": "maliense", "Argelia": "argelino", "Túnez": "tunecino",
         "Egipto": "egipcio", "Alemania": "alemán", "Italia": "italiano", "Inglaterra": "inglés", "Reino Unido": "británico",
         "Países Bajos": "neerlandés", "Bélgica": "belga", "Croacia": "croata", "Serbia": "serbio", "Suiza": "suizo",
         "Austria": "austriaco", "Dinamarca": "danés", "Suecia": "sueco", "Noruega": "noruego", "Polonia": "polaco", "Chequia": "checo",
         "República Checa": "checo", "Eslovaquia": "eslovaco", "Eslovenia": "esloveno", "Hungría": "húngaro", "Rumanía": "rumano",
         "Grecia": "griego", "Turquía": "turco", "Ucrania": "ucraniano", "Rusia": "ruso", "Georgia": "georgiano", "Armenia": "armenio",
         "Albania": "albanés", "Kosovo": "kosovar", "Bosnia": "bosnio", "Bosnia y Herzegovina": "bosnio", "Montenegro": "montenegrino",
         "Macedonia del Norte": "macedonio", "Islandia": "islandés", "Irlanda": "irlandés", "Escocia": "escocés", "Gales": "galés",
         "Irlanda del Norte": "norirlandés", "Estados Unidos": "estadounidense", "México": "mexicano", "Canadá": "canadiense",
         "Colombia": "colombiano", "Venezuela": "venezolano", "Ecuador": "ecuatoriano", "Perú": "peruano", "Paraguay": "paraguayo",
         "Chile": "chileno", "Bolivia": "boliviano", "Japón": "japonés", "Corea del Sur": "surcoreano", "China": "chino",
         "Australia": "australiano", "Guinea Ecuatorial": "ecuatoguineano", "Guinea": "guineano", "Guinea-Bisáu": "bisauguineano",
         "Cabo Verde": "caboverdiano", "Gabón": "gabonés", "RD Congo": "congoleño", "República Democrática del Congo": "congoleño",
         "Burkina Faso": "burkinés", "Gambia": "gambiano", "Angola": "angoleño", "Mozambique": "mozambiqueño",
         "República Dominicana": "dominicano", "Honduras": "hondureño", "Costa Rica": "costarricense", "Panamá": "panameño",
         "Cuba": "cubano", "Haití": "haitiano", "Jamaica": "jamaicano", "Israel": "israelí", "Irán": "iraní", "Irak": "iraquí",
         "Arabia Saudí": "saudí", "Finlandia": "finlandés", "Luxemburgo": "luxemburgués", "Andorra": "andorrano", "Lituania": "lituano",
         "Letonia": "letón", "Estonia": "estonio", "Bielorrusia": "bielorruso", "Moldavia": "moldavo", "Bulgaria": "búlgaro",
         "Chipre": "chipriota", "Malta": "maltés", "Sierra Leona": "sierraleonés", "Togo": "togolés", "Benín": "beninés",
         "Zambia": "zambiano", "Zimbabue": "zimbabuense", "Sudáfrica": "sudafricano", "Kenia": "keniano", "Mauritania": "mauritano",
         "Comoras": "comorense", "Filipinas": "filipino", "Indonesia": "indonesio", "Nueva Zelanda": "neozelandés",
         "Curazao": "curazoleño", "Surinam": "surinamés", "Guatemala": "guatemalteco", "El Salvador": "salvadoreño",
         "Nicaragua": "nicaragüense", "Congo": "congoleño", "Santo Tomé y Príncipe": "santotomense", "Rumania": "rumano",
         "Mali": "maliense", "Catar": "catarí", "Qatar": "catarí"}
# nombres de país como los da Wikidata («Reino de los Países Bajos») y como se dicen
_PAIS = {"Reino de los Países Bajos": "Países Bajos", "Reino de Dinamarca": "Dinamarca", "Reino de España": "España",
         "Reino de Bélgica": "Bélgica", "Reino de Noruega": "Noruega", "Reino de Suecia": "Suecia", "Rumania": "Rumanía", "Mali": "Malí",
         "Qatar": "Catar"}


def lista_es(xs) -> str:
    """«España», «España y Gabón», «España, Francia y Gabón»; «e» delante de i- («Georgia e Israel»)."""
    xs = [x for x in xs if x]
    if len(xs) < 2:
        return "".join(xs)
    # el país que ya lleva «y» va al final: «Croacia y Bosnia y Herzegovina», no «Bosnia y Herzegovina y Croacia»
    xs = [x for x in xs if " y " not in x] + [x for x in xs if " y " in x]
    ult = xs[-1]
    y = "e" if _re.match(r"(?i)(i|hi)(?!e)", ult) else "y"
    return f"{', '.join(xs[:-1])} {y} {ult}"


def paises(nac: str) -> list[str]:
    """«Reino de los Países Bajos y Nigeria» → [«Países Bajos», «Nigeria»]; «Bosnia y Herzegovina» es un país, no dos;
    «selección de fútbol de España» → [«España»]; «Dinamarca (Reino de Dinamarca)» → [«Dinamarca»]."""
    t = _re.sub(r"^selecci[oó]n (?:de f[uú]tbol )?(?:de |del )?", "", str(nac or "").strip(), flags=_re.I)
    trozos = [_re.sub(r"\s*\([^)]*\)$", "", x.strip()) for x in _re.split(r",\s*|\s+[ye]\s+", t) if x.strip()]
    out, i = [], 0
    while i < len(trozos):
        j = next((j for j in range(len(trozos), i + 1, -1) if " y ".join(trozos[i:j]) in _GENT), i + 1)
        x = " y ".join(trozos[i:j])
        out.append(_PAIS.get(x, x))
        i = j
    return [x for x in dict.fromkeys(out) if x and not _re.fullmatch(r"Q\d+", x)]


def pais(nac: str) -> str:
    """«Reino de los Países Bajos y Nigeria» → «Países Bajos y Nigeria»; «España y Francia y Gabón» → «España, Francia y Gabón»."""
    return lista_es(paises(nac))


def gentilicio(nac: str) -> str:
    """«Turquía» → «turco»; «España y Marruecos» → «español y marroquí»; «español, francés y gabonés»; "" si falta alguno."""
    gs = [_GENT.get(x) for x in paises(nac)]
    return "" if not gs or None in gs else lista_es(list(dict.fromkeys(gs)))


_ORD = r"(?:Primer|Segundo|Tercer|Cuarto|Quinto|Sexto|S[eé]ptimo|Octavo|Noveno|D[eé]cimo)\w*"


def lugar(t) -> str:
    """El sitio donde nació, como se dice: «XVI Distrito de París» → «París», «Municipio de Denville» → «Denville»,
    «Arnsberg (Sauerland)» → «Arnsberg»; fuera las etiquetas que son un id de Wikidata («Q10509»)."""
    t = str(t or "").strip()
    if not t or _re.fullmatch(r"Q\d+", t):
        return ""
    t = _re.sub(rf"^(?:[IVXLC]+|{_ORD}|\d+\.?º?)\s+(?:Distrito|Arrondissement|distrito)\s+(?:de\s+)?", "", t)
    t = _re.sub(r"^(?:Municipio|Comuna|Distrito|Concejo|Ayuntamiento)\s+de\s+", "", t)
    t = _re.sub(r"\s*\([^)]*\)$", "", t)
    return t.strip()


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


@_ft.lru_cache(maxsize=None)
def _escudo(e: str):
    from . import crests as _cr
    return _cr.club(e)


def _mismo(a: str, b: str) -> bool:
    """¿El mismo club con dos nombres (Wikidata, ESPN o nuestra base)? Un filial no es su primer equipo."""
    if _plano(nombre_club(a)) == _plano(nombre_club(b)):
        return True
    ka, kb = _escudo(a), _escudo(b)
    fa, fb = bool(_FIL.search(a)) or ka[2], bool(_FIL.search(b)) or kb[2]
    return ka[0] is not None and ka[0] == kb[0] and fa == fb


LIGA = {"P": "Primera", "S": "Segunda"}


@_ft.lru_cache(maxsize=None)
def _cubierto() -> frozenset:
    """{(año en que empieza la temporada, equipo)} de los partidos con cifras por jugador (Primera desde 2015-16 y Segunda desde 2021-22)."""
    out = set()
    for path in LIGAS.values():
        if not path.exists():
            continue
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as con:
            q = "SELECT DISTINCT season, home, away FROM matches WHERE match_id IN (SELECT match_id FROM player_stats)"
            for s, h, a in con.execute(q):
                y = _anio(s)
                out |= {(y, h), (y, a)}
    return frozenset(out)


def _cifras_de_ahora(x: dict, tr: list[dict], actual: str) -> None:
    """La etapa abierta del club de ahora (25/12/2026): la fuente se queda atrás y la ficha se contradecía (Mbappé, 79 partidos
    abajo y 83 arriba). Si toda la etapa cae dentro de lo que tenemos, mandan nuestras cifras; si empezó antes o alguna
    temporada se jugó en una liga que no tenemos, nunca se baja una cifra: la mayor de las dos."""
    filas = [(y, r.get("pj") or 0, r.get("gol") or 0) for r in tr if r.get("e") == actual and (y := _anio(r.get("t")))]
    ini = x.get("d")
    if ini is None:           # sin año en la fuente: las temporadas seguidas que acaban en la de ahora
        anios, y = {f[0] for f in filas}, AHORA
        while y in anios:
            ini, y = y, y - 1
    if ini is None:
        return
    mias = [f for f in filas if f[0] >= ini - 1]     # ini - 1: quien llegó en enero tiene el año siguiente al de su primera temporada
    if not mias:
        return
    pj, gol = sum(f[1] for f in mias), sum(f[2] for f in mias)
    if all((y, actual) in _cubierto() for y in range(ini, AHORA + 1)):
        x["pj"], x["gol"] = pj, gol
    elif x.get("pj") is not None:
        x["pj"], x["gol"] = max(x["pj"], pj), max(x.get("gol") or 0, gol)


def _con_tabla(xs: list[dict], tr: list[dict], actual: str, ligas: bool) -> list[dict]:
    """Completa las etapas de Wikidata o ESPN con nuestra tabla de temporadas (Primera desde 2015-16 y Segunda desde 2021-22):
    pone partidos y goles a las etapas que no los traen (si la etapa no empezó antes de lo que tenemos de ese club), los años
    que faltan, cierra las etapas que Wikidata deja abiertas sin serlo y añade los clubes que no están (Enric Gallego: Getafe,
    Osasuna y el Tenerife de ahora). Una etapa con minutos en el primer equipo ya no es cantera."""
    filas = [{"s": a, "e": r["e"], "pj": r.get("pj") or 0, "gol": r.get("gol") or 0, "l": LIGA.get(r.get("l"), r.get("l"))}
             for r in tr or [] if (a := _anio(r.get("t")))]
    if not filas:
        return xs
    # si la fuente no tiene aún su club de ahora, se quedó atrás: lo que deja abierto ya no lo está (Carlos Clerc, Espanyol)
    vieja = not any(_mismo(x["e"], actual) for x in xs)
    # dentro de una misma temporada (fichajes a mitad), primero el club en el que ya estaba y al final el que sigue la siguiente
    por = {}
    for f in filas:
        por.setdefault(f["s"], set()).add(f["e"])
    filas.sort(key=lambda f: (f["s"], 0 if f["e"] in por.get(f["s"] - 1, ()) else 2 if f["e"] in por.get(f["s"] + 1, ()) else 1))
    ult = filas[-1]["s"]
    sueltas = []
    for f in filas:
        best = None
        for x in xs:
            if not _mismo(x["e"], f["e"]):
                continue
            d, h = x.get("d"), x.get("h")
            lo, hi = (d - 1 if d is not None else -9999), (h if h is not None else 9999)
            if not lo <= f["s"] <= hi:
                continue
            nucleo = (d is None or f["s"] >= d) and (h is None or f["s"] <= max(h - 1, d if d is not None else h - 1))
            if best is None or (nucleo and not best[0]):
                best = (nucleo, x)
        if best:
            best[1].setdefault("_f", []).append(f)
        else:
            sueltas.append(f)
    for x in xs:
        fs = x.pop("_f", None)
        if not fs:
            continue
        x["_pt"] = True
        s0, s1 = fs[0]["s"], fs[-1]["s"]
        if x.get("pj") is None and (x.get("d") is None or x["d"] >= s0):
            x["pj"], x["gol"] = sum(f["pj"] for f in fs), sum(f["gol"] for f in fs)
        if x.get("d") is None:
            x["d"] = s0
        if x.get("h") is None and not (s1 == ult and _mismo(x["e"], actual)):
            x["h"] = s1 + 1
        if ligas:
            x["lg"] = list(dict.fromkeys((x.get("lg") or []) + [f["l"] for f in fs]))
    nuevas: list[dict] = []
    for f in sueltas:   # temporadas seguidas en el mismo club (aunque falte alguna que no tenemos, como la del Tenerife en 1.ª RFEF)
        p = nuevas[-1] if nuevas else None
        if p and _mismo(p["e"], f["e"]):
            p["pj"] += f["pj"]; p["gol"] += f["gol"]; p["_s1"] = f["s"]
            if f["l"] not in p["lg"]:
                p["lg"].append(f["l"])
        else:
            nuevas.append({"e": f["e"], "d": f["s"], "_s1": f["s"], "pj": f["pj"], "gol": f["gol"], "lg": [f["l"]], "_pt": True, "_nv": True})
    for x in nuevas:
        x["h"] = None if (x["_s1"] == ult and _mismo(x["e"], actual)) else x["_s1"] + 1
        if not ligas:
            x.pop("lg")
    if vieja:   # la etapa abierta acaba cuando empieza la siguiente que sale en nuestra tabla con otro club
        for o in xs:
            if o.get("h") is None and o.get("d") is not None and not _mismo(o["e"], actual):
                luego = [n["d"] for n in xs + nuevas if n is not o and n.get("_pt") and n.get("d") is not None
                         and n["d"] > o["d"] and not _mismo(n["e"], o["e"])]
                if luego:
                    o["h"] = min(luego)
    return sorted(xs + nuevas, key=lambda x: (x["d"] if x.get("d") is not None else (x["h"] if x.get("h") is not None else 9999),
                                               x["h"] if x.get("h") is not None else 9999))


def _N_el_club(n: str) -> str:
    from . import nombres as N
    return N.el_club(n)


def recorrido(B: dict, actual: str, fn: str | None, esc: dict, tr: list[dict] | None = None, slug=None) -> list[dict]:
    """Etapas de «De dónde viene», de la más antigua a la de ahora: {n nombre, nh como se dice en un texto, c escudo, sg siglas,
    d, h, pj, gol, lg ligas, t etiqueta (hoy, fil, ces, can), de club que lo cedió}. `esc` recoge los escudos usados (id -> data
    URI); `tr`, la tabla de temporadas de nuestra base, completa lo que falta (salvo en una trayectoria corregida a mano)."""
    from . import crests as _cr
    if B.get("wcl"):
        xs = [{"e": x["e"], "d": _anio(x.get("d")), "h": _anio(x.get("h")), "pj": x.get("pj"), "gol": x.get("gol")} for x in B["wcl"]]
    else:       # sin Wikidata, las ligas de clubes de ESPN (temporadas «2018-19»: la etapa acaba el año siguiente)
        xs = [{"e": x["e"], "d": _anio(x.get("d")), "h": (_anio(x.get("h")) or 0) + (1 if "-" in str(x.get("h")) else 0) or None,
               "lg": [l for l in (x.get("l") or []) if l]} for x in (B.get("et") or [])]
    # fuera las etiquetas que son un id de Wikidata («Q61401905») y las etapas sin ningún año, que no se pueden colocar
    xs = [x for x in xs if x.get("e") and not _re.fullmatch(r"Q\d+", str(x["e"]).strip()) and (x["d"] is not None or x["h"] is not None)]
    if not B.get("mano"):
        xs = _con_tabla(xs, tr, actual, ligas=not B.get("wcl"))
    by = _anio(fn)
    out: list[dict] = []
    for x in xs:
        x["n"] = nombre_club(x["e"])
        if nombre_hablado(x["e"]) != x["n"]:
            x["nh"] = nombre_hablado(x["e"])
        p = out[-1] if out else None
        # el mismo club dos veces seguidas y una sin cifras (Cancelo: Barcelona 2026-2026 y 2026-…): una sola etapa
        if p and p["n"] == x["n"] and (p.get("pj") is None or x.get("pj") is None) and (p["h"] is None or x["d"] is None or x["d"] <= p["h"]):
            p["d"] = p["d"] if p["d"] is not None else x["d"]
            p["h"] = x["h"]
            for k in ("pj", "gol"):
                v = (p.get(k) or 0) + (x.get(k) or 0)
                p[k] = v if (p.get(k) is not None or x.get(k) is not None) else None
            p["_pt"] = p.get("_pt") or x.get("_pt")
            continue
        out.append(x)
    ya = _plano(actual)
    es_actual = lambda x: ya in _plano(x["n"]) or _plano(x["n"]) in ya or _cr.club(x["e"])[0] == _cr.club(actual)[0] is not None
    if out and not B.get("wcl") and es_actual(out[-1]):
        out[-1]["h"] = None                          # ESPN: la temporada de ahora sigue abierta
    if not any(es_actual(x) for x in out[-2:]):     # Wikidata aún no tiene su club de ahora
        out.append({"e": actual, "n": nombre_club(actual), "d": None, "h": None})
        if nombre_hablado(actual) != out[-1]["n"]:
            out[-1]["nh"] = nombre_hablado(actual)
    fin = lambda x: x["h"] if x["h"] is not None else AHORA
    fil = lambda x: bool(_FIL.search(x["e"])) or x.get("_fp")
    # cantera: antes de los 18 y sin partidos con el primer equipo (ni en Wikidata ni en nuestra tabla: Andrés Fernández, Granada 2015-16)
    joven = lambda x: by and x["d"] and x["d"] - by < 18 and not x.get("pj") and not x.get("_pt")
    for x in out:
        k, uri, padre = _escudo(x["e"])
        x["_fp"] = padre
        if k and not padre and slug and slug(k):     # 19/12/2026: el club de la etapa abre su ficha si está en este panel (no los filiales)
            x["s"] = slug(k)
        if k:
            cid = _cid(k)
            esc[cid] = uri
            x["c"] = cid
        else:
            x["sg"] = sigla(_limpio(x["e"]))
    for i, x in enumerate(out):
        hoy = i == len(out) - 1 and x["h"] is None and es_actual(x)
        # cedido: la etapa cae dentro de la de otro club (que no es su filial ni su cantera) y empieza antes de que acabe; si empiezan
        # el mismo año, el otro club tiene que seguir dos años más (Oblak al Beira-Mar sí; Aubameyang al Barça, que luego fue al
        # Chelsea, no); si es la de ahora, el club que lo cedió tiene que seguir abierto (Cancelo y Aubameyang no están cedidos)
        # (una etapa sacada de nuestra tabla no cede a nadie: son temporadas en las que jugó con ese club, una detrás de otra)
        pa = None if x["d"] is None else next((o for o in out if o is not x and not fil(o) and not joven(o) and not o.get("_nv") and o["n"] != x["n"] and o["d"] is not None
                                                 and o["d"] <= x["d"] and (o["h"] is None if hoy else
                                                 (x["d"] < fin(o) and fin(x) <= fin(o) and (o["d"] < x["d"] or fin(o) - fin(x) >= 2)))), None)
        x["t"] = "hoy" if hoy else "fil" if fil(x) else "ces" if pa else "can" if joven(x) else ""
        if pa and (x["t"] in ("ces", "hoy")):
            x["de"] = pa.get("nh") or pa["n"]
            x["dea"] = _N_el_club(x["de"])
    # ya con las etiquetas puestas, el mismo club dos veces seguidas, una a continuación de la otra, va en una sola etapa
    # (Cancelo: Valencia 2014-2015 y 2015-2018), con las cifras sumadas, o la mayor si es la misma etapa repetida
    res: list[dict] = []
    for x in out:
        p = res[-1] if res else None
        if (p and p["n"] == x["n"] and p["h"] is not None and x["d"] is not None and x["d"] <= p["h"]
                and p["t"] in ("", "ces") and x["t"] in ("", "ces", "hoy")):
            # la misma etapa repetida: mismos años o las mismas cifras (ESPN repite a veces el total del club en dos filas)
            igual = (p["d"], p["h"]) == (x["d"], x["h"]) or bool(p.get("pj") and (p.get("pj"), p.get("gol")) == (x.get("pj"), x.get("gol")))
            for k in ("pj", "gol"):
                a, b = p.get(k), x.get(k)
                p[k] = None if a is None and b is None else (max(a or 0, b or 0) if igual else (a or 0) + (b or 0))
            p["h"] = x["h"]
            p["_pt"] = p.get("_pt") or x.get("_pt")
            if x["t"] == "hoy":
                p["t"], de = "hoy", x.get("de")
            else:
                p["t"] = p["t"] if p["t"] == x["t"] and p.get("de") == x.get("de") else ""
                de = p.get("de") if p["t"] == "ces" else None
            p.pop("de", None); p.pop("dea", None)
            if de:
                p["de"], p["dea"] = de, _N_el_club(de)
            continue
        res.append(x)
    if res and res[-1].get("t") == "hoy" and not B.get("mano"):
        _cifras_de_ahora(res[-1], tr or [], actual)
    for x in res:                                    # «Antes jugó en la Real Sociedad, el Athletic y la Roma»
        x["nha"] = _N_el_club(x.get("nh") or x["n"])
    return [{k: v for k, v in x.items() if k != "e" and not k.startswith("_") and v not in (None, "", [])} for x in res]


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
    # años imposibles (Wikidata: «1120»; o antes de cumplir 14), fuera
    by = _anio(B.get("fn"))
    ok_y = lambda y: y if y is not None and 1900 < y <= AHORA + 1 and (by is None or y >= by + 14) else None
    for x in ([a] if a else []) + inf:
        x["d"], x["h"] = ok_y(x.get("d")), ok_y(x.get("h"))
    # la misma categoría dos veces (Wikidata la repite a veces: Lamine Yamal, sub-15 y sub-15): una sola, con las cifras sumadas
    jun: dict = {}
    for x in inf:
        y = jun.get(x["k"])
        if y is None:
            jun[x["k"]] = dict(x)
            continue
        for k in ("pj", "gol"):
            y[k] = None if y.get(k) is None and x.get(k) is None else (y.get(k) or 0) + (x.get(k) or 0)
        y["d"] = min((v for v in (y.get("d"), x.get("d")) if v is not None), default=None)
        y["h"] = max((v for v in (y.get("h"), x.get("h")) if v is not None), default=None)
    inf = sorted(jun.values(), key=lambda x: x["k"])
    if a and a.get("t"):        # un torneo de las inferiores no es de la absoluta (Tsitaishvili: la Eurocopa sub-21 de 2023)
        de_inf = {t for x in inf for t in (x.get("t") or [])}
        a["t"] = [t for t in a["t"] if t not in de_inf]
    limpio = lambda x: {k: v for k, v in x.items() if k in ("d", "h", "pj", "gol", "t") and v not in (None, "", [])}
    otros = [{"n": q if qa else ", ".join(x["n"] for x in qi), "pj": tot, "gol": sum(x.get("gol") or 0 for x in ([qa] if qa else []) + qi)}
             for q, qa, qi, tot in paises[1:]] + [{"n": x["n"], "pj": x.get("pj"), "gol": x.get("gol")} for x in xs if _REG.search(x["n"])]
    return {k: v for k, v in {"p": p_, "fl": banderas.codigo(p_), "a": limpio(a) if a else None,
            "i": [{"c": "Olímpica" if x["k"] == 23.5 else f"Sub-{x['k']}", **limpio(x)} for x in inf],
            "o": [{k: v for k, v in o.items() if v not in (None, "", 0) or k == "n"} for o in otros]}.items() if v}


def _bio(b: dict) -> dict:
    """La biografía tal como la llevan las fichas (antes de montar la trayectoria y la selección)."""
    wd = b.get("wd") or {}
    clubes_wd = [{"e": c["e"], "c": _cid(c["e"]), **{k: c[k] for k in ("d", "h", "pj", "gol") if k in c}}
                 for c in wd.get("cl", []) if not c.get("sel")]
    sel_wd = [{"e": c["e"], **{k: c[k] for k in ("d", "h", "pj", "gol") if k in c}} for c in wd.get("cl", []) if c.get("sel")]
    return {k: v for k, v in {
        "nac": " y ".join(wd["nac"]) if wd.get("nac") else b.get("nac"), "fn": b.get("fn"),
        "cm": wd.get("cm") or b.get("cm"), "kg": b.get("kg"),
        "lu": wd.get("lugar"), "pl": wd.get("pais_nac"), "wiki": wd.get("wiki"),
        "wcl": clubes_wd,                                   # trayectoria de Wikidata (con cantera, filiales y cesiones)
        "et": [] if clubes_wd else etapas(b.get("cl") or []),   # si no, la de ESPN
        "wsel": sel_wd, "sel": [] if sel_wd else (b.get("sel") or [])}.items() if v}


def _cortas(out: dict, D: pd.DataFrame, liga_actual: str, bios: dict, sl) -> list[str]:
    """Las fichas cortas (`fichas_cortas`): quien está en las bajas o en los fichajes y aún no ha jugado este año."""
    from . import crests as _cr, fichas_cortas, fichajes, nombres as _N
    nuevos = []
    for x in fichas_cortas.lista():
        pid, eq = x["pid"], x["equipo"]
        if pid in out:
            continue
        g = D[(D.player_id == pid) & (D.minutes > 0)]     # sus temporadas anteriores, solo para completar «De dónde viene»
        tr = [{"t": sea, "l": liga[0], "e": t, "pj": len(y), "gol": int(pd.to_numeric(y.totalGoals, errors="coerce").fillna(0).sum())}
              for (sea, liga, t), y in g.groupby(["season", "liga", "team"], sort=False)]
        n = x["jugador"]
        rec = {"n": str(g.sort_values("date").player.iloc[-1]).strip() if len(g) else n, "e": eq, "eh": _N.el(eq), "eo": _N.oficial(eq),
               "ek": _N.corto(eq), "c": _cid(eq), "l": liga_actual, "s": sl(eq), "k": _cr.color(eq), "tm": 0,
               "p": x["pos"] or None, "tr": [], "ul": [], "corta": 1, "_tr": sorted(tr, key=lambda r: r["t"], reverse=True)}
        b = bios.get(pid)
        if b and not b.get("descartado"):
            rec["b"] = _bio(b)
        st = fichas_cortas.estado(x)
        if st:
            rec["st"] = st
        f = fichajes.ultimo(pid) or x["fichaje"]
        if f:
            rec["fch"] = fichajes.frase_ficha(f)
        out[pid] = rec
        nuevos.append(pid)
    return nuevos


def build(liga_actual: str, out_dir, fichas: set | None = None) -> int:
    """Escribe el JSON de los jugadores que han jugado esta temporada en `liga_actual`. Devuelve cuántos."""
    D = _cargar()
    if D.empty:
        return 0
    season = D[D.liga == liga_actual].season.max()
    # partidos que ha jugado cada equipo en cada liga y temporada (19/12/2026): para poner los minutos del jugador frente a los de su equipo
    tm_all = D.groupby(["season", "liga", "team"]).match_id.nunique().to_dict()
    actuales = D[(D.liga == liga_actual) & (D.season == season)]
    ids = set(actuales.player_id)
    # partidos sin las paradas de los porteros: ESPN no las dio en 2021-22, en media temporada 2020-21 ni en unos cincuenta partidos
    # de 2022-23 (venían a 0). Se nota porque nadie para nada y aun así hubo al menos dos tiros a puerta más que goles. Una
    # temporada en la que faltan en más de uno de cada diez partidos enseña «—», no un total que se queda corto (11/12/2026:
    # «0 paradas» en 38 partidos)
    if "saves" in D.columns:
        pm = D.assign(_sv=pd.to_numeric(D.saves, errors="coerce").fillna(0)).groupby("match_id").agg(
            sv=("_sv", "sum"), tp=("hst", "first"), tp2=("ast", "first"), g1=("fthg", "first"), g2=("ftag", "first"))
        sin_sv = set(pm[(pm.sv == 0) & ((pm.tp + pm.tp2) - (pm.g1 + pm.g2) >= 2)].index)
    else:
        sin_sv = set()
    base = D[D.minutes > 0].assign(_a=lambda x: x.season.str[:4].astype(int)).groupby("player_id")._a.agg(["min", "max"])
    D0 = D      # todas las temporadas, también de quien no ha jugado este año (fichas cortas)
    D = D[D.player_id.isin(ids)].copy()
    D["tit"] = (D.starter == 1).astype(int)
    for c in COLS:
        D[c] = pd.to_numeric(D[c], errors="coerce").fillna(0)
    fichas = fichas or set()
    from .report import slug as _slug
    from . import report as _R0      # W7 (aprobado el 18/12/2026): la nota de cada partido de esta temporada en esta liga
    NT: dict = {}
    for mid_ in actuales.match_id.unique():
        try:
            for pid_, v_ in _R0.notas_pid(mid_).items():
                NT[(mid_, pid_)] = v_
        except Exception:
            pass
    from .biografias import cargar as _bios, coherencia as _coh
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
            sv_ok = x.match_id.isin(sin_sv).mean() <= .1   # las paradas de la temporada, si constan (como mucho falta un partido de cada diez)
            tray.append({"t": sea, "l": liga[0], "e": team, "c": _cid(team), **({"s": sl(team)} if sl(team) else {}), "pj": len(x), "ti": int(x.tit.sum()),
                         **({"tm": int(tm_all[(sea, liga, team)])} if tm_all.get((sea, liga, team)) else {}),
                         **{v: int(x[k].sum()) for k, v in COLS.items() if int(x[k].sum())},
                         **({"sv": int(x.sv_.sum()) if sv_ok else None, "gc": int(x.gc_.sum()), "cs": int(x.cs_.sum())} if es_portero else {})})
        tray.sort(key=lambda r: (r["t"], r["e"]), reverse=True)
        ult = []
        for r in g.tail(6).iloc[::-1].itertuples():
            casa = r.team == r.home
            riv = r.away if casa else r.home
            gf, gc = (r.fthg, r.ftag) if casa else (r.ftag, r.fthg)
            slug = _slug(r.match_id)
            fi = (slug + "-final") if (slug + "-final") in fichas else ""
            from . import nombres as _nm   # 13/12/2026: el nombre corto en la tarjeta («Atlético», no «Atlético de M…» cortado en el móvil)
            ult.append({"f": f"{r.date:%Y-%m-%d}", "r": _nm.corto(riv), "c": _cid(riv), **({"s": sl(riv)} if sl(riv) else {}), "cs": int(casa),
                        "res": (f"{int(gf)}-{int(gc)}" if gf == gf else ""), **({"fi": fi} if fi else {"m": r.match_id}),
                        "min": int(r.minutes), "tit": int(r.starter == 1), "gol": int(r.totalGoals), "asi": int(r.goalAssists),
                        "am": int(r.yellowCards), "ro": int(r.redCards),
                        **({"nt": NT[(r.match_id, str(pid))]} if (r.match_id, str(pid)) in NT else {}),
                        **({"sv": None if r.match_id in sin_sv else int(r.sv_), "gc": int(r.gc_)} if es_portero else {})})
        # su equipo es el del último partido en la liga del panel: en Segunda, un chico del Sanse que debuta con la Real Sociedad
        # sigue siendo del Sanse (Daniel Díaz), y en Primera, de la Real Sociedad
        en_liga = g[g.liga == liga_actual]
        ultimo = (en_liga if len(en_liga) else g).iloc[-1]
        from . import nombres as _N
        out[pid] = {"n": str(ultimo.player).strip(), "e": ultimo.team, "eh": _N.el(ultimo.team), "eo": _N.oficial(ultimo.team),
                    "ek": _N.corto(ultimo.team), "c": _cid(ultimo.team), "l": ultimo.liga, "s": sl(ultimo.team),
                    "k": _cr.color(ultimo.team), "tm": int(pj_eq.get(ultimo.team, 0)),
                    "p": puesto(g[g.starter == 1].pos), "tr": tray, "ul": ult}
        nts = [NT[(m_, str(pid))] for m_ in g[(g.liga == liga_actual) & (g.season == season)].match_id if (m_, str(pid)) in NT]
        if len(nts) >= 3:      # la nota media de la temporada, con tres partidos o más
            out[pid]["nm"], out[pid]["nn"] = round(sum(nts) / len(nts), 2), len(nts)
        b = bios.get(pid)
        # la fecha de nacimiento tiene que cuadrar con lo que ha jugado (biografias.coherencia): si no, ni ESPN ni Wikidata valen
        coh = _coh(b, tuple(int(v) for v in base.loc[pid])) if b and pid in base.index else "ok"
        if coh == "descartar":
            b, out[pid]["_sin_cara"] = None, True
        elif coh == "trayectoria":   # vale la persona (Wikidata la confirma); la trayectoria de ESPN mezcla a otro jugador
            b = {**b, "cl": [], "sel": []}
        if b and not b.get("descartado"):
            out[pid]["b"] = _bio(b)
    cortas = []
    try:      # 25/12/2026: todo nombre se puede pulsar, también sin haber jugado este año
        cortas = _cortas(out, D0, liga_actual, bios, sl)
    except Exception as ex:
        print(f"[aviso] fichas cortas: {ex}")
    from . import caras          # cara del jugador (foto libre de Wikimedia Commons), si la hay
    cred = caras.creditos()
    for pid in out:
        f = None if out[pid].pop("_sin_cara", None) else caras.data_uri(pid)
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
        B = rec.get("b") or {}
        try:
            # sin biografía, la trayectoria sale de nuestra tabla de temporadas, si ha pasado por más de un club
            rc = recorrido(B, rec["e"], B.get("fn"), esc, rec.pop("_tr", None) or rec["tr"], slug=sl)
            if not (B.get("wcl") or B.get("et")) and len(rc) < 2:
                rc = []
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
        if B.get("nac"):
            # Wikidata da a ingleses, escoceses y galeses como del «Reino Unido»: si juega con Inglaterra (o Escocia, Gales,
            # Irlanda del Norte) se dice «inglés» (pedido por el usuario el 11/12/2026); con otra selección se queda «británico»
            ps = paises(B["nac"])
            casa = _re.sub(r"\s+sub-\d+$", "", str((sx or {}).get("p") or ""))
            if casa in ("Inglaterra", "Escocia", "Gales", "Irlanda del Norte") and "Reino Unido" in ps:
                ps = list(dict.fromkeys(casa if x == "Reino Unido" else x for x in ps))
            if len(ps) > 1:     # 25/12/2026: con varias nacionalidades, solo el país de su selección (si no hay o no está entre ellas, la primera)
                ps = [x for x in paises(casa) if x in ps][:1] or ps[:1]
            gs = [_GENT.get(x) for x in ps]
            B["gn"] = "" if not gs or None in gs else lista_es(list(dict.fromkeys(gs)))
            B["nac"] = lista_es(ps) if ps else ""
            from . import banderas as _bd
            B["nfl"] = _bd.codigo(ps[0]) if ps else ""     # bandera (código del SVG) de la primera nacionalidad, arriba en la cabecera
            if not B["nfl"]:
                B.pop("nfl")
            if not B["nac"]:
                B.pop("nac"); B.pop("gn", None)
        for k in ("lu", "pl"):          # el sitio y el país donde nació, como se dicen, y sin ids de Wikidata
            if B.get(k):
                B[k] = lugar(B[k]) if k == "lu" else pais(B[k])
                if not B[k]:
                    B.pop(k)
        if B.get("sx") and _re.fullmatch(r"Q\d+", str(B["sx"].get("p") or "")):
            B.pop("sx")                 # una selección sin nombre (solo el id de Wikidata) no se enseña
        if B:
            rec["b"] = B
    aparte = {k: out.pop(k) for k in cortas}     # los bloques de datos de la temporada son para quien ha jugado
    try:   # cómo marca, mapa de tiros y comparador de la ficha (fichas_extra.py, bocetos del 10/12/2026)
        from . import fichas_extra
        fichas_extra.jugadores_extra(out, LIGAS[liga_actual], season)
    except Exception as ex:
        print(f"[aviso] fichas de jugador, datos de los bloques nuevos: {ex}")
    try:   # tres bloques con datos que no enseñábamos (fichas_datos.py, 19/12/2026)
        from . import fichas_datos as _fd
        _fd.goles_jugadores(out, LIGAS[liga_actual], season)      # solo hay datos en Primera; en Segunda no añade nada
        _fd.bajas_jugadores(out, LIGAS[liga_actual], season, config.ROOT / "data" / ("segunda" if liga_actual == "Segunda" else "") / "bajas_hist.jsonl")
        _fd.estados_jugadores(out, LIGAS[liga_actual], season)    # lesionado, de baja o sancionado, junto al nombre (C24, 20/12/2026)
    except Exception as ex:
        print(f"[aviso] fichas de jugador, goles y bajas: {ex}")
    try:   # «Cedido al Málaga desde el 21 de diciembre» (fichajes, 22/12/2026)
        from . import fichajes
        for pid_, rec in out.items():
            f_ = fichajes.ultimo(pid_)
            if f_:
                rec["fch"] = fichajes.frase_ficha(f_)
    except Exception as ex:
        print(f"[aviso] fichas de jugador, fichajes: {ex}")
    try:   # «Goles evitados» de los porteros (porteros.py, 20/12/2026; solo Primera, donde hay narración jugada a jugada)
        from . import porteros as _pt
        _pt.jugadores(out, LIGAS[liga_actual], season)
    except Exception as ex:
        print(f"[aviso] fichas de jugador, goles evitados: {ex}")
    out.update(aparte)
    from . import crests as _cr_   # escudos de clubes que ya no están en Primera ni Segunda (Zaragoza, Alcorcón, Ibiza; 23/12/2026)
    suyos = _cr_.load()
    usados = set(re.findall(r'"c":"([0-9a-f]{8})"', json.dumps(out, separators=(",", ":"))))
    for cid, club in _VISTOS.items():
        if cid in usados and cid not in esc and club not in suyos:
            uri = _cr_.club(club)[1]
            if uri:
                esc[cid] = uri
    from . import banderas as _bdm   # las banderas SVG que usan las fichas de esta liga (cabecera y «Con la selección»)
    bd = {c: _bdm.uri(c) for c in sorted({x for r_ in out.values() for x in ((r_.get("b") or {}).get("nfl"), ((r_.get("b") or {}).get("sx") or {}).get("fl")) if x})}
    from pathlib import Path
    od = Path(out_dir) / "jugadores"
    od.mkdir(parents=True, exist_ok=True)
    from . import report as _rp      # los nombres con sus tildes, como en el resto del panel
    (od / f"{season}.json").write_text(_rp.con_acentos(json.dumps({"temporada": season, "j": out, "cr": esc, "bd": bd}, ensure_ascii=False, separators=(",", ":"))),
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
  const cargar = () => datos = datos || window.LabDatos("jugadores/" + window.LAB_TEMPORADA + ".json")
    .then(d => {   // escudos de los clubes de las trayectorias (los de fuera de LaLiga no vienen en la página)
      if (d.bd) { const st = document.createElement("style"); st.textContent = Object.entries(d.bd).map(([k, v]) => `.bdr-${k}{background-image:url(${v})}`).join(""); document.head.appendChild(st); }
      if (d.cr) { const st = document.createElement("style"); st.textContent = Object.entries(d.cr).map(([k, v]) => `.crx-${k}{background-image:url(${v})}`).join(""); document.head.appendChild(st); }
      return d; }).catch(e => { datos = null; throw e; });   // el fallo no se guarda: la próxima ficha lo vuelve a intentar
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const cr = (c, s) => c ? `<i class="cr crx crx-${c}" style="--s:${s}px" aria-hidden="true"></i>` : "";
  const fd = d => { const [y, m, dd] = d.split("-"); return `${dd}/${m}/${y.slice(2)}`; };
  const pn = (n, uno, varios) => `${n} ${n === 1 ? uno : varios}`;
  // dentro de una frase, del uno al nueve en letra (21/12/2026); en casillas y etiquetas sigue `pn`, con la cifra
  const L9 = ["", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve"];
  const pl9 = (n, uno, varios, fem) => n === 1 ? `${fem ? "una" : "un"} ${uno}` : n > 1 && n < 10 ? `${L9[n]} ${varios}` : `${n} ${varios}`;
  const mil = n => String(Math.round(n || 0)).replace(/\B(?=(\d{3})+(?!\d))/g, ".");   // 1.050, como el comparador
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
    } catch (e) { delete sec.dataset.caras; }
  }
  window.addEventListener("hashchange", carasEquipo);
  setTimeout(carasEquipo, 400);
  async function open(id, host) {
    const turno = host._t = (host._t || 0) + 1;   // si mientras carga se abre otra cosa, esta ya no pinta (22/12/2026)
    host.innerHTML = "<p class='note av-f'>Cargando la ficha…</p>";
    const aviso = txt => { host.innerHTML = `<a class="back" href="#v-equipos"><i class="fl">←</i> Todos los equipos</a><p class="note av-f">${txt}</p>`; if (window.LabVuelta) window.LabVuelta(host); };
    let J;
    try { J = (await cargar()).j[id]; } catch (e) { if (host._t === turno) {
      aviso("No se ha podido cargar la ficha. Puede ser la conexión. <button type='button' class='re-c'>Volver a intentarlo</button>");
      const b = host.querySelector(".re-c"); if (b) b.onclick = () => open(id, host);
    } return; }
    if (host._t !== turno) return;
    if (!J) { aviso("No tenemos datos de este jugador."); return; }
    const act = J.tr.filter(r => r.t === (J.tr[0] || {}).t);   // vacío en las fichas cortas
    const K = ["pj", "ti", "min", "gol", "asi", "tir", "am", "ro", "sv", "gc", "cs"];
    const GK = J.p === "Portero" && (J.corta || J.tr.some(r => "sv" in r));
    J.tr.forEach(r => { if (!("nosv" in r)) r.nosv = GK && r.sv == null; K.forEach(k => { r[k] = r[k] || 0; }); });   // sin paradas en la base: «—», no 0
    const LIGA = {P: "Primera", S: "Segunda"};
    const s = act.reduce((a, r) => { for (const k of K) a[k] = (a[k] || 0) + r[k]; return a; }, {});
    s.nosv = act.some(r => r.nosv);
    const sv = r => r.nosv ? "—" : r.sv;
    const tot = J.tr.reduce((a, r) => { for (const k of ["pj", "gol", "asi", "gc", "cs"]) a[k] = (a[k] || 0) + r[k]; return a; }, {});
    const equipos = [...new Set(J.tr.map(r => r.e))];
    const kp = (l, v, sub) => `<div class="kp1"><span class="kp-l">${l}</span><b>${v}</b>${sub ? `<small>${sub}</small>` : ""}</div>`;
    const p90 = (x, m) => m >= 270 ? (90 * x / m).toFixed(2).replace(".", ",") + " por 90'" : "";
    const filas = J.tr.map(r => `<tr><td class="l">${esc(r.t)}</td><td class="l tm-r">${cr(r.c, 18)}${esc(r.e)}</td><td class="l">${esc(LIGA[r.l] || r.l)}</td>
      <td>${r.pj}</td><td>${r.ti}</td><td>${mil(r.min)}</td><td><b>${r.gol}</b></td><td>${r.asi}</td><td>${r.tir}</td>
      <td>${r.am}${r.ro ? ` · ${r.ro} R` : ""}</td></tr>`).join("");
    const ult = J.ul.map(u => `<tr><td class="l">${fd(u.f)}</td><td class="l tm-r">${u.cs ? "vs" : "en"} ${cr(u.c, 18)}${esc(u.r)}</td>
      <td>${u.fi ? `<a href="#${u.fi}">${esc(u.res)}</a>` : `<a href="#a/${encodeURIComponent(u.m)}">${esc(u.res)}</a>`}</td>
      <td>${u.min}'${u.tit ? "" : ' <span class="w-l">(suplente)</span><span class="w-s">sup.</span>'}</td><td>${u.gol ? '<i class="lu-g" title="Gol"></i>'.repeat(Math.min(u.gol, 4)) : ""}${u.asi ? ` ${u.asi} asist.` : ""}</td>
      <td>${u.am ? '<i class="lu-ta" title="Amarilla"></i>' : ""}${u.ro ? '<i class="lu-tr" title="Roja"></i>' : ""}</td></tr>`).join("");
    const B = J.b || {};
    // la edad con el calendario, no con días entre 365,25: el día del cumpleaños ya cuenta el año nuevo
    const edad = B.fn ? (() => { const [y, m, d] = B.fn.split("-").map(Number), h = new Date();
      return h.getFullYear() - y - ((h.getMonth() + 1 < m || (h.getMonth() + 1 === m && h.getDate() < d)) ? 1 : 0); })() : null;
    const MES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
    const fdl = d => { const [y, m, dd] = d.split("-"); return `${+dd} de ${MES[+m - 1]} de ${y}`; };   // como en la ficha del entrenador
    const lista = a => a.length > 1 ? a.slice(0, -1).join(", ") + (/^(i|hi)(?!e)/i.test(a[a.length - 1]) ? " e " : " y ") + a[a.length - 1] : a.join("");
    const minTxt = n => `${mil(n)} ${n === 1 ? "minuto" : "minutos"}`;
    // «(8 de titular)», «(todos de titular)», «(ninguno de titular)», «, de titular», «, saliendo del banquillo»
    const titTxt = (pj, ti) => pj === 1 ? (ti ? " de titular" : " saliendo del banquillo") : ti === 0 ? " (ninguno de titular)" : ti === pj ? " (todos de titular)" : ` (${ti < 10 ? L9[ti] : ti} de titular)`;
    // portero: «con 12 paradas, 9 goles encajados y 2 porterías a cero», «sin encajar goles»
    const gkTxt = (r, nosv) => { const a = [!nosv && r.sv ? pl9(r.sv, "parada", "paradas", 1) : "", r.gc ? pl9(r.gc, "gol encajado", "goles encajados") : "", r.cs ? pl9(r.cs, "portería a cero", "porterías a cero", 1) : ""].filter(Boolean);
      return a.length ? "con " + lista(a) : "sin encajar goles"; };
    // «con 3 goles y 2 asistencias», «con 1 gol y sin asistencias», «sin goles ni asistencias»
    const golAsi = (g, a) => g && a ? `con ${pl9(g, "gol", "goles")} y ${pl9(a, "asistencia", "asistencias", 1)}` : g ? `con ${pl9(g, "gol", "goles")} y sin asistencias`
      : a ? `sin goles y con ${pl9(a, "asistencia", "asistencias", 1)}` : "sin goles ni asistencias";
    const alto = B.cm ? (B.cm / 100).toFixed(2).replace(".", ",") + " m" : "";
    const RC = B.rc || [], SX = B.sx || null;   // «De dónde viene» y «Con la selección» (jugadores.recorrido y jugadores.seleccion)
    // sin repetir clubes, y sin el de ahora con otro nombre (el Sanse y la Real Sociedad, el Athletic y el «Athletic Club»)
    const hoyR = RC.find(x => x.t === "hoy") || {};
    const plano = t => String(t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/\b(fc|cf|sad|club|de|b)\b/g, "").replace(/\s+/g, " ").trim();
    const yaE = new Set([plano(J.e), plano(J.ek), plano(hoyR.n), plano(hoyR.nh)].filter(Boolean));
    // RC va de la etapa más antigua a la de ahora: se respeta ese orden (por año de inicio). Un club que se repite en etapas no seguidas sale
    // otra vez; el mismo club en etapas seguidas, una sola vez
    const antes = RC.filter(x => x.t !== "hoy" && x.t !== "fil" && x.t !== "can" && !yaE.has(plano(x.nh || x.n)) && !yaE.has(plano(x.n)))
      .sort((a, b) => (a.d ?? 0) - (b.d ?? 0) || (a.h ?? 9999) - (b.h ?? 9999))
      .filter((x, i, v) => !i || plano(x.nh || x.n) !== plano(v[i - 1].nh || v[i - 1].n));
    const cifras = (pj, gol) => [pj ? pl9(pj, "partido", "partidos") : "", !GK && gol ? pl9(gol, "gol", "goles") : ""].filter(Boolean).join(" y ");
    const minE = act.filter(r => r.e === J.e).reduce((a, r) => a + r.min, 0);   // solo los de su equipo (no los del filial o el primer equipo)
    const pct = J.tm ? Math.min(100, Math.round(100 * minE / (J.tm * 90))) : null;
    const tl = (e_, s_, c, px) => s_ ? `<a class="jp-tl" href="#${s_}">${cr(c, px)}${esc(e_)}</a>` : `<span class="jp-tl">${cr(c, px)}${esc(e_)}</span>`;
    const anillo = pct == null ? "" : `<div class="jp-ring" title="${minTxt(minE)} de ${mil(J.tm * 90)} posibles con ${esc(J.eh || J.e)}">
      <svg viewBox="0 0 120 120" aria-hidden="true"><circle cx="60" cy="60" r="50" class="jp-r0"/><circle cx="60" cy="60" r="50" class="jp-r1" pathLength="100" stroke-dasharray="${pct} 100"/></svg>
      <b>${pct}<small>&#8239;%</small></b><span>de los minutos de su equipo</span></div>`;
    const chips = [J.p, edad ? edad + " años" : "", alto, B.lu ? "Nacido en " + B.lu : ""].filter(Boolean);
    const kpi = (l, v, sub) => `<div class="jp-k1"><b>${v}</b><span>${l}</span>${sub ? `<small>${sub}</small>` : ""}</div>`;
    const maxMin = Math.max(1, ...J.tr.map(r => r.min));
    const pcT = r => Math.min(100, 100 * r.min / (r.tm * 90));   // la parte de los minutos de su equipo que jugó esa temporada
    const temporadas = J.tr.map(r => `<li class="jp-s"><span class="jp-st">${esc(r.t)}</span>${tl(r.e, r.s, r.c, 20)}<span class="jp-lg">${esc(LIGA[r.l] || r.l)}</span>
      <span class="jp-bar" title="${r.tm ? `${mil(r.min)} de ${mil(r.tm * 90)} minutos posibles con su equipo` : `${mil(r.min)} minutos`}"><i style="width:${Math.max(2, r.tm ? pcT(r) : 100 * r.min / maxMin).toFixed(0)}%"></i></span>
      <span class="jp-nums"><span><b>${r.pj}</b> PJ</span><span><b>${mil(r.min)}</b> min${r.tm ? ` · ${Math.round(pcT(r))}&#8239;%` : ""}</span>${GK ? `${r.nosv ? `<span><b>&ndash;</b> paradas</span>` : `<span><b>${sv(r)}</b> ${r.sv === 1 ? "parada" : "paradas"}</span>`}<span><b>${r.gc}</b> ${r.gc === 1 ? "encajado" : "encajados"}</span><span><b>${r.cs}</b> a cero</span>` : `<span><b>${r.gol}</b> ${r.gol === 1 ? "gol" : "goles"}</span><span><b>${r.asi}</b> asist.</span>`}<span><b>${r.am}</b> <i class="lu-ta" title="Amarillas"></i>${r.ro ? ` <b>${r.ro}</b> <i class="lu-tr" title="Rojas"></i>` : ""}</span></span></li>`).join("");
    const partidos = J.ul.map(u => { const [gf, gc] = String(u.res).split("-").map(Number); const g = gf > gc ? "g" : gf < gc ? "p" : "e";
      return `<article class="jp-m jp-m-${g}"><a class="jp-mgo" href="#${u.fi || "a/" + encodeURIComponent(u.m)}" aria-label="Ver el partido contra ${esc(u.r)}: ${esc(u.res)}"></a><span class="jp-mf">${fd(u.f)} · ${u.cs ? "en casa" : "fuera"}</span>
      <span class="jp-mr">${u.s ? `<a class="jp-tl" href="#${u.s}" title="Ver ${esc(u.r)}">${cr(u.c, 30)}<b>${esc(u.r)}</b></a>` : `${cr(u.c, 30)}<b>${esc(u.r)}</b>`}</span><span class="jp-ms">${esc(u.res)}</span>
      <span class="jp-bar" title="${u.min} minutos"><i style="width:${Math.min(100, 100 * u.min / 90).toFixed(0)}%"></i></span>
      <span class="jp-mm">${u.min}' ${u.tit ? "de titular" : "saliendo del banquillo"}</span>
      <span class="jp-mi">${u.nt != null ? `<i class="jp-mn ${u.nt >= 7 ? "hi" : u.nt < 6 ? "lo" : "md"}" title="Su nota">${u.nt.toFixed(1).replace(".", ",")}</i>` : ""}${GK && u.sv != null ? `<em>${pn(u.sv, "parada", "paradas")}${u.gc === 0 && u.min >= 85 ? " · a cero" : ""}</em>` : ""}${u.gol ? '<i class="lu-g" title="Gol"></i>'.repeat(Math.min(u.gol, 4)) : ""}${u.asi ? ` <em>${u.asi} asist.</em>` : ""}${u.am ? ' <i class="lu-ta" title="Amarilla"></i>' : ""}${u.ro ? ' <i class="lu-tr" title="Roja"></i>' : ""}</span></article>`; }).join("");
    // «De dónde viene», formato «Recorrido» (boceto B, 10/12/2026): del club de ahora hacia atrás, con los años en grande, partidos y
    // goles con barra; las cesiones, metidas hacia dentro. Sin escudo, una placa con las siglas del club.
    const mxPj = Math.max(1, ...RC.map(x => x.pj || 0));
    const escR = (x, px) => x.c ? `<i class="cr crx crx-${x.c}" style="--s:${px}px" aria-hidden="true"></i>` : `<span class="jp-bdg" style="--s:${px}px" aria-hidden="true"><b>${esc(x.sg || "")}</b></span>`;
    const ETQ = {hoy: "Ahora", ces: "Cesión", fil: "Filial", can: "Cantera"};
    const pasos = RC.slice().reverse().map((x, i) => `<li class="jp-rc${x.t ? " jp-rc-" + x.t : ""}" style="--i:${i}"><div class="jp-rc-y"><b>${x.d ?? ""}</b><span>${x.t === "hoy" ? "hoy" : x.h && x.h !== x.d ? x.h : ""}</span></div>
      <div class="jp-rc-c">${x.s ? `<a class="jp-rc-l" href="#${esc(x.s)}" title="Ver ${esc(x.nh || x.n)}" aria-label="Ver ${esc(x.nh || x.n)}">${escR(x, x.t === "hoy" ? 52 : 40)}</a>` : escR(x, x.t === "hoy" ? 52 : 40)}<div class="jp-rc-t"><p class="jp-rc-n">${x.s ? `<a class="jp-tl" href="#${esc(x.s)}"><b>${esc(x.n)}</b></a>` : `<b>${esc(x.n)}</b>`}${x.t ? `<em class="jp-tag jp-tag-${x.t}">${ETQ[x.t]}</em>` : ""}</p>
      ${x.de ? `<p class="jp-rc-s">Cedido por ${esc(x.dea || "el " + x.de)}</p>` : (x.lg || []).length ? `<p class="jp-rc-s">${x.lg.map(esc).join(" · ")}</p>` : ""}
      ${x.pj ? `<p class="jp-rc-k"><span><b>${x.pj}</b> ${x.pj === 1 ? "partido" : "partidos"}</span>${!GK && x.gol ? `<span><b>${x.gol}</b> ${x.gol === 1 ? "gol" : "goles"}</span>` : ""}</p><i class="jp-rc-bar" style="--w:${(x.pj / mxPj).toFixed(3)}"></i>`
        : x.t === "can" ? `<p class="jp-rc-s">En las categorías inferiores</p>` : x.t === "fil" ? `<p class="jp-rc-s">En el filial</p>` : ""}</div></div></li>`).join("");
    // «El jugador en 30 segundos», formato «Ficha técnica» (boceto A, 19/12/2026): casillas con icono y cifra grande; cada una solo si hay dato
    const IC = d => `<svg class="j30-ic" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;
    const ICO = {edad: '<rect x="3.5" y="5" width="17" height="15" rx="2"/><path d="M3.5 10h17M8 3v4M16 3v4"/>',
      alto: '<path d="M7 3v18M7 3l-2.5 2.5M7 3l2.5 2.5M7 21l-2.5-2.5M7 21l2.5-2.5"/><path d="M13 6h6M13 10h4M13 14h6M13 18h4"/>',
      pais: '<path d="M12 21s-6.5-5.6-6.5-11a6.5 6.5 0 0 1 13 0c0 5.4-6.5 11-6.5 11z"/><circle cx="12" cy="10" r="2.3"/>',
      pos: '<rect x="3" y="5" width="18" height="14" rx="1.5"/><path d="M12 5v14M3 9.5h3.5v5H3M21 9.5h-3.5v5H21"/><circle cx="12" cy="12" r="2.5"/>',
      sel: '<path d="M12 3l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.3 6.8 19.1l1-5.8L3.5 9.2l5.9-.9z"/>',
      temp: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>', desde: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7v5l3.5 2"/>'};
    const casilla = (cl, lab, ico, cuerpo, sub) => `<div class="j30-c ${cl}"><div class="j30-top"><span class="j30-lab">${lab}</span>${IC(ICO[ico])}</div>${cuerpo}${sub ? `<span class="j30-sm">${sub}</span>` : ""}</div>`;
    const grande = (v, u) => `<div class="j30-big"><span class="j30-num">${v}</span>${u ? `<span class="j30-u">${u}</span>` : ""}</div>`;
    const tri = a => `<div class="j30-big"><div class="j30-tri">${a.map(([v, u]) => `<div><span class="j30-num">${v}</span><span class="j30-u">${u}</span></div>`).join("")}</div></div>`;
    const tres = r => GK ? [[r.pj, "partidos"], [r.gc, r.gc === 1 ? "encajado" : "encajados"], [r.cs, "a cero"]] : [[r.pj, "partidos"], [r.gol, r.gol === 1 ? "gol" : "goles"], [r.asi, "asist."]];
    const fnc = B.fn ? B.fn.split("-").reverse().join("/") : "";
    const sxA0 = SX && SX.a, sxI0 = (SX && SX.i) || [];
    const casillas = [
      edad ? casilla("", "Edad", "edad", grande(edad, "años"), fnc ? `Nació el ${fnc}` : "") : "",
      alto ? casilla("", "Altura", "alto", grande(alto.replace(" m", ""), "m"), B.kg ? `${esc(String(B.kg).replace(".", ","))} kg` : "") : "",
      B.nac ? casilla("", "País", "pais", `<div class="j30-big"><span class="j30-pais">${B.nfl ? `<i class="bdr bdr-${esc(B.nfl)}" role="img" aria-label="${esc(B.nac)}"></i>` : ""}<span class="j30-num j30-t">${esc(B.nac)}</span></span></div>`, B.lu ? `Nacido en ${esc(B.lu)}` : "") : "",
      J.p ? casilla("", "Posición", "pos", `<div class="j30-big"><span class="j30-num j30-t">${esc(J.p)}</span></div>`, `Juega en ${tl(J.eh || J.e, J.s, J.c, 16)}`) : "",
      sxA0 ? casilla("", "Internacional", "sel", sxA0.pj ? grande(sxA0.pj, sxA0.pj === 1 ? "partido" : "partidos") : `<div class="j30-big"><span class="j30-num j30-t">Absoluto</span></div>`,
          `${!GK && sxA0.gol ? pl9(sxA0.gol, "gol", "goles") + " " : ""}con la absoluta de ${esc(SX.p)}`)
        : sxI0.length ? casilla("", "Internacional", "sel", `<div class="j30-big"><span class="j30-num j30-t">Inferiores</span></div>`,
          `Inferiores de ${esc(SX.p)}: ${lista([...new Set(sxI0.map(x => x.c))].map(esc))}`) : "",
      casilla("j30-w", "Esta temporada", "temp", tri(tres(s))),
      J.tr.length > act.length ? casilla("j30-w", `Desde ${esc(J.tr[J.tr.length - 1].t)}`, "desde", tri(tres(tot)), "en Primera y Segunda") : "",
    ].filter(Boolean);
    const kAnt = (x, px) => `<div class="j30-k">${escR(x, px)}<span>${x.s ? `<a class="jp-tl" href="#${esc(x.s)}">${esc(x.nh || x.n)}</a>` : esc(x.nh || x.n)}</span>${x.t === "hoy" ? `<small><em class="jp-tag jp-tag-hoy">Ahora</em></small>` : x.d ? `<small>${x.d}</small>` : ""}</div>`;
    const carrera = antes.length ? `<div class="j30-ante"><span class="j30-lab">Antes jugó en</span><div class="j30-fila">${[...antes.slice(-5).map(x => kAnt(x, 40)), hoyR.n ? kAnt(hoyR, 40) : ""].filter(Boolean).join('<span class="j30-ar" aria-hidden="true">&#8250;</span>')}</div></div>` : "";
    const resumen30 = `<div class="j30-g">${casillas.join("")}</div>${carrera}`;
    // «Con la selección»: bloque azul marino con la bandera, partidos y goles en grande y la escalera de las inferiores
    const sxA = SX && SX.a, sxI = (SX && SX.i) || [];
    const per = a => a.d ? (a.h ? (a.h === a.d ? `En ${a.d}` : `De ${a.d} a ${a.h}`) : `Desde ${a.d}`) : "";
    const seleccion = SX ? `<section class="axc"><header class="axc-h"><h3>Con la selección</h3></header>
      <div class="jp-sx"><div class="jp-sx-h">${SX.fl ? `<i class="bdr bdr-${esc(SX.fl)} jp-sx-fl" role="img" aria-label="${esc(SX.p)}"></i>` : ""}<div><small>${sxA ? "Internacional absoluto" : "Internacional en categorías inferiores"}</small><b>${esc(SX.p)}</b>${sxA && per(sxA) ? `<span>${per(sxA)}</span>` : ""}</div></div>
      ${sxA && sxA.pj ? `<div class="jp-sx-k"><div><b>${sxA.pj}</b><span>${sxA.pj === 1 ? "partido" : "partidos"}</span></div>${GK ? "" : `<div><b>${sxA.gol || 0}</b><span>${sxA.gol === 1 ? "gol" : "goles"}</span></div>`}</div>` : ""}
      ${sxA && !sxA.pj && (sxA.t || []).length ? `<p class="jp-sx-t">${sxA.t.map(esc).join(" · ")}</p>` : ""}
      ${sxI.length ? `<div class="jp-sx-i">${sxA ? '<details class="pl-dd pl-s"><summary>Ver las inferiores</summary><div class="pl-in">' : ""}<p>${sxA ? "Antes, en las inferiores" : "Sus categorías"}</p><ol class="jp-esc">${sxI.map((x, i) => `<li style="--h:${i}"><b>${esc(x.c)}</b><span>${x.pj ? pn(x.pj, "partido", "partidos") : (x.t || []).length ? x.t.map(esc).join(", ") : per(x) || "–"}${!GK && x.gol ? ` · ${pn(x.gol, "gol", "goles")}` : ""}</span></li>`).join("")}${sxA ? `<li class="jp-esc-a" style="--h:${sxI.length}"><b>Absoluta</b><span>${sxA.pj ? pn(sxA.pj, "partido", "partidos") : per(sxA)}</span></li>` : ""}</ol>${sxA ? "</div></details>" : ""}</div>` : ""}
      ${(SX.o || []).length ? `<p class="jp-sx-o">También: ${SX.o.map(o => esc(o.n) + (o.pj ? ` (${cifras(o.pj, o.gol)})` : "")).join("; ")}.</p>` : ""}</div></section>` : "";
    // aviso de baja, junto al nombre (C24, 20/12/2026): el mismo icono que en las listas (W16: cruz roja si está lesionado o de baja, tarjeta roja si está sancionado)
    const stTxt = (() => { const S = J.st; if (!S) return "";
      const base = S.k === "san" ? esc("Sancionado" + (S.s ? " " + S.s : "")) : S.k === "les" ? "Lesionado" : "De baja";
      const V = S.vt, ult = S.v || S.hv, ya = V && ult && ult < new Date().toISOString().slice(0, 10);
      if (!V || ya) return base;
      if (V.k === "fuera") return `${base} · fuera el resto de la temporada`;
      return `${base} · <span class="est-l">vuelta prevista ${V.c}</span><span class="est-c">vuelta: ${V.c}</span>`; })();
    const estado = (stTxt ? `<span class="jp-est jp-est-${J.st.k === "san" ? "san" : "les"}" title="${esc(J.st.m || "")}"><i class="jp-ic" aria-hidden="true"></i><span>${stTxt}</span></span>` : "") + (J.fch ? `<p class="jp-fch">${esc(J.fch)}</p>` : "");
    // las líneas que se ven sin abrir «De dónde viene» y «temporada a temporada» (C25, 20/12/2026)
    const aa = y => y == null ? "" : String(y);
    const resRecorrido = (() => {   // una frase: cuántos clubes antes del de ahora y desde cuándo está; solo con lo que hay
      const eh = String(J.eh || J.e), de = eh.startsWith("el ") ? "del " + eh.slice(3) : "de " + eh;
      const n = new Set(antes.map(x => plano(x.nh || x.n))).size, d = hoyR.d;
      if (!n) return `En ${esc(eh)}${d ? " desde " + d : ""}.`;
      const cu = pl9(n, "club", "clubes");
      return `${cu.charAt(0).toUpperCase() + cu.slice(1)} antes ${esc(de)}${d ? ", adonde llegó en " + d : ""}.`;
    })();
    // ficha corta (25/12/2026): aún no ha jugado este año. Cabecera, club, puesto, estado y, si los tenemos, de dónde viene y la selección
    if (J.corta) {
      host.innerHTML = `<a class="back" href="#${J.s ? esc(J.s) : "v-equipos"}"><i class="fl">←</i> ${J.s ? "Volver " + esc(/^el /.test(J.eh || "") ? "al " + J.eh.slice(3) : "a " + (J.eh || J.e)) : "Todos los equipos"}</a>
        <header class="jp-h" style="--c:${esc(J.k || "#f0b23e")}">
          ${J.s ? `<a class="jp-ph" href="#${J.s}" title="Ver ${esc(J.eh || J.e)}" aria-label="Ver ${esc(J.eh || J.e)}">` : `<div class="jp-ph">`}${J.f ? `<img src="${J.f}" width="150" height="150" alt="" title="Foto: ${esc(J.fc || "Wikimedia Commons")}">` : cr(J.c, 110)}${J.s ? "</a>" : "</div>"}
          <div class="jp-id"><p class="jp-eq">${tl(J.eo || J.e, J.s, J.c, 22)}<span>${esc(J.l)}</span>${B.nac ? `<span class="jp-nac">${B.nfl ? `<i class="bdr bdr-${esc(B.nfl)}" role="img" aria-label="${esc(B.nac)}"></i>` : ""}${esc(B.nac)}</span>` : ""}</p><h2 class="jp-n">${esc(J.n)}</h2>${estado}
            ${J.st && J.st.t ? `<p class="jp-mot">${esc(J.st.t)}</p>` : ""}${chips.length ? `<p class="jp-ch">${chips.map(c => `<span>${esc(c)}</span>`).join("")}</p>` : ""}</div></header>
        <div class="ax">${RC.length ? `<section class="axc"><header class="axc-h"><h3>De dónde viene</h3></header><p class="pl-res">${resRecorrido}</p><details class="pl-dd pl-s"><summary>Ver de dónde viene</summary><div class="pl-in"><ol class="jp-rcs">${pasos}</ol></div></details></section>` : ""}${seleccion}</div>`;
      if (window.LabVuelta) window.LabVuelta(host);
      return;
    }
    const resTemporadas = (() => {
      const lg = [...new Set(J.tr.map(r => LIGA[r.l] || r.l))].sort((a, b) => a === "Primera" ? -1 : b === "Primera" ? 1 : 0);
      return `${mil(tot.pj)} ${tot.pj === 1 ? "partido" : "partidos"} en ${lista(lg)} desde ${esc(J.tr[J.tr.length - 1].t)}.`;
    })();
    // «Volver» sin origen (enlace directo o compartido): a su equipo; con origen lo reescribe show() (LabVuelta, report.py)
    host.innerHTML = `<a class="back" href="#${J.s ? esc(J.s) : "v-equipos"}"><i class="fl">←</i> ${J.s ? "Volver " + esc(/^el /.test(J.eh || "") ? "al " + J.eh.slice(3) : "a " + (J.eh || J.e)) : "Todos los equipos"}</a>
      <header class="jp-h" style="--c:${esc(J.k || "#f0b23e")}">
        ${J.s ? `<a class="jp-ph" href="#${J.s}" title="Ver ${esc(J.eh || J.e)}" aria-label="Ver ${esc(J.eh || J.e)}">` : `<div class="jp-ph">`}${J.f ? `<img src="${J.f}" width="150" height="150" alt="" title="Foto: ${esc(J.fc || "Wikimedia Commons")}">` : cr(J.c, 110)}${J.s ? "</a>" : "</div>"}
        <div class="jp-id"><p class="jp-eq">${tl(J.eo || J.e, J.s, J.c, 22)}<span>${esc(J.l)}</span>${B.nac ? `<span class="jp-nac">${B.nfl ? `<i class="bdr bdr-${esc(B.nfl)}" role="img" aria-label="${esc(B.nac)}"></i>` : ""}${esc(B.nac)}</span>` : ""}</p><h2 class="jp-n">${esc(J.n)}</h2>${estado}
          <p class="jp-ch">${chips.map(c => `<span>${esc(c)}</span>`).join("")}</p>${J.nm != null ? `<p class="jp-nt ${J.nm >= 7 ? "hi" : J.nm < 6 ? "lo" : "md"}" title="La media de sus notas en esta Liga"><b>${J.nm.toFixed(1).replace(".", ",")}</b><span>Nota media<br><small>en ${J.nn} partidos</small></span></p>` : ""}</div>${anillo}</header>
      <div class="jp-kp${GK && J.ge ? " jp-kp7" : ""}">${kpi(s.pj === 1 ? "Partido" : "Partidos", s.pj, s.ti + " de titular")}${kpi(s.min === 1 ? "Minuto" : "Minutos", mil(s.min), pct == null ? "" : minE === s.min ? `de ${mil(J.tm * 90)} posibles` : `${mil(minE)} con ${esc(J.eh || J.e)}, de ${mil(J.tm * 90)} posibles`)}${GK
        ? kpi(s.sv === 1 && !s.nosv ? "Parada" : "Paradas", sv(s), s.nosv ? "" : p90(s.sv, s.min)) + kpi(s.gc === 1 ? "Gol encajado" : "Goles encajados", s.gc, p90(s.gc, s.min)) + kpi("Tiros parados", !s.nosv && (s.sv + s.gc) ? Math.round(100 * s.sv / (s.sv + s.gc)) + "&#8239;%" : "–", !s.nosv && (s.sv + s.gc) ? `de ${s.sv + s.gc} a puerta` : "") + kpi(s.cs === 1 ? "Portería a cero" : "Porterías a cero", s.cs, "") + (J.ge ? `<div class="jp-k1 jp-k-ge" title="Goles que le habrían entrado a un portero medio con sus tiros a puerta (${String(J.ge[3]).replace(".", ",")}) menos los que ha encajado (${J.ge[4]})"><b>${(J.ge[0] > 0.049 ? "+" : J.ge[0] < -0.049 ? "−" : "") + Math.abs(J.ge[0]).toFixed(1).replace(".", ",")}</b><span>Goles evitados</span><small><i class="jp-ge-p">${J.ge[1]}.º de ${J.ge[2]}</i></small></div>` : "")
        : kpi(s.gol === 1 ? "Gol" : "Goles", s.gol, p90(s.gol, s.min)) + kpi(s.asi === 1 ? "Asistencia" : "Asistencias", s.asi, p90(s.asi, s.min)) + kpi(s.tir === 1 ? "Tiro" : "Tiros", s.tir, p90(s.tir, s.min)) + kpi(s.am + (s.ro || 0) === 1 ? "Tarjeta" : "Tarjetas", s.am + (s.ro || 0), [s.am ? s.am + (s.am === 1 ? " amarilla" : " amarillas") : "", s.ro ? s.ro + (s.ro === 1 ? " roja" : " rojas") : ""].filter(Boolean).join(" · "))}</div>
      <div class="ax">
      <section class="axc ax-hero"><header class="axc-h"><h3>El jugador en 30 segundos</h3></header>${resumen30}</section>
      ${partidos ? `<section class="axc jp-par"><header class="axc-h"><h3>Sus últimos partidos</h3></header><div class="jp-ms-g">${partidos}</div></section>` : ""}
      ${RC.length ? `<section class="axc"><header class="axc-h"><h3>De dónde viene</h3></header><p class="pl-res">${resRecorrido}</p><details class="pl-dd pl-s"><summary>Ver de dónde viene</summary><div class="pl-in"><ol class="jp-rcs">${pasos}</ol>
        ${!B.mano && RC.some(x => x.lg) ? `<p class="note">Las temporadas más antiguas pueden faltar.</p>` : ""}</div></details></section>` : ""}
      ${seleccion}
      <section class="axc"><header class="axc-h"><h3>En Primera y Segunda, temporada a temporada</h3></header><p class="pl-res">${resTemporadas}</p><details class="pl-dd pl-s"><summary>Ver temporada a temporada</summary><div class="pl-in"><ol class="jp-ss${GK ? " jp-ss-gk" : ""}">${temporadas}</ol>
        <p class="note">La barra y el porcentaje son la parte de los minutos de su equipo que jugó cada temporada (con cesiones o cambios a mitad de año, frente a todos los partidos del equipo). Primera desde 2015-16 y Segunda desde 2021-22 (lo que hay en nuestras fuentes).</p></div></details></section></div>`;
    if (window.LabVuelta) window.LabVuelta(host);
    if (window.LabFx) window.LabFx.jugador(id, J, host, cargar);   // cómo marca, mapa de tiros y comparador (fichas_extra.py)
    if (window.LabFd) window.LabFd.jugador(id, J, host);   // cómo le llegan los goles y lesiones (fichas_datos.py)
    // Menú de apartados (19/12/2026): barra fija con un botón por bloque que tenga este jugador; marca el que se lee (según el desplazamiento)
    const CORTO = {"El jugador en 30 segundos": "En 30 segundos", "Sus últimos partidos": "Partidos", "Cómo marca": "Cómo marca", "Mapa de tiros": "Mapa de tiros",
      "Comparar con otro jugador": "Comparar", "De dónde viene": "Trayectoria", "Con la selección": "Selección",
      "Cómo le llegan los goles": "Goles", "Lesiones y bajas": "Bajas"};
    const apart = [];
    const kpEl = host.querySelector(".jp-kp"); if (kpEl) apart.push(["Cifras", kpEl]);
    host.querySelectorAll(".ax > .axc").forEach(el => { const t = (el.querySelector("h3") || {}).textContent; if (!t) return;
      apart.push([CORTO[t] || (t.indexOf("temporada a temporada") > 0 ? "Temporadas" : t.split(" ").slice(0, 2).join(" ")), el]); });
    const hd = host.querySelector(".jp-h");
    if (hd && apart.length > 2) {
      const nav = document.createElement("nav"); nav.className = "jp-nav"; nav.setAttribute("aria-label", "Apartados de la ficha");
      nav.innerHTML = apart.map((x, i) => `<button type="button" data-i="${i}">${esc(x[0])}</button>`).join("");
      hd.insertAdjacentElement("afterend", nav);
      const bs = [...nav.querySelectorAll("button")], quieto = matchMedia("(prefers-reduced-motion: reduce)");
      apart.forEach(x => x[1].classList.add("jp-sec"));
      const borde = () => { nav.classList.toggle("mas", nav.scrollLeft + nav.clientWidth < nav.scrollWidth - 4); nav.classList.toggle("mas-i", nav.scrollLeft > 4); };
      let act = -1;
      const marca = i => { if (i === act) return; act = i; bs.forEach((b, k) => { b.classList.toggle("on", k === i); if (k === i) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current"); });
        const b = bs[i]; if (b && nav.scrollWidth > nav.clientWidth) nav.scrollTo({left: b.offsetLeft - (nav.clientWidth - b.offsetWidth) / 2, behavior: quieto.matches ? "auto" : "smooth"}); };
      nav.addEventListener("scroll", borde, {passive: true}); borde();
      nav.addEventListener("click", ev => { const b = ev.target.closest("button"); if (!b) return; const el = apart[+b.dataset.i][1];
        marca(+b.dataset.i);
        el.querySelectorAll(":scope > details.pl-s").forEach(x => { x.open = true; }); if (window.__abreDet) window.__abreDet(el);
        if (window.LabIr) window.LabIr(el, {resta: () => nav.offsetHeight}); else el.scrollIntoView(); });
      // El apartado marcado es el último cuyo comienzo ya ha pasado por debajo del menú (la barra de arriba y el propio menú);
      // se recalcula en cada desplazamiento y, tras pulsar un botón, cuando termina el desplazamiento suave
      const lee = s => { if (!nav.isConnected || nav.closest("[hidden]")) return -1;
        const fi = window.LabIr && window.LabIr.fijo(), kf = fi ? apart.findIndex(x => x[1] === fi) : -1;
        if (kf >= 0) return kf;   // el botón pulsado se queda marcado hasta que la persona se mueve
        const base = nav.getBoundingClientRect().bottom + 24;
        let k = 0; apart.forEach((x, i) => { if (x[1].getBoundingClientRect().top <= base) k = i; });
        const fin = s ? s.vh + s.y >= s.alto - 4 : innerHeight + scrollY >= document.documentElement.scrollHeight - 4;
        return fin ? apart.length - 1 : k; };
      const calcula = () => { const k = lee(); if (k >= 0) marca(k); };
      window.__jpSc = {lee, pinta: k => { if (k >= 0) marca(k); }};
      if (!window.__jpReg) { window.__jpReg = 1;   // un solo apunte: atiende a la ficha de jugador que esté montada
        (window.__labSc = window.__labSc || []).push({lee: s => { const j = window.__jpSc; return j ? [j, j.lee(s)] : null; },
          pinta: d => { if (d) d[0].pinta(d[1]); }}); }
      calcula();
    }
  }
  window.LabPlayer = {open};
})();
</script>
"""

from . import fichas_datos as _fdj
VISOR_JS += _fdj.JS
