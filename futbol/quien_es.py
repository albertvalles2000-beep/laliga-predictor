"""Datos de «¿Quién es?», uno de los «Juegos del día» (la página la monta futbol/juegos.py).

Hay un escondido cada día y alternan: uno de Primera de ahora y, al siguiente, una leyenda que pasó por Primera.

    datos(hoy)                 -> los de Primera (reports/jugadores) y las leyendas (data/leyendas.json; las
                                  que pueden salir, con su carrera en data/leyendas_carreras.txt)
    calendario(D, previo, hoy) -> fecha → escondido; se alarga solo y nunca cambia un día ya puesto (data/quien_es.json)

El calendario se guarda revuelto (el repositorio es público).
"""
from __future__ import annotations

import base64
import datetime as dt
import io
import json
import random
import re
import unicodedata
from pathlib import Path

from . import banderas, config, crests

REPORTS = config.ROOT / "reports"
CALENDARIO = config.ROOT / "data" / "quien_es.json"
LEYENDAS = config.ROOT / "data" / "leyendas.json"
CARRERAS = config.ROOT / "data" / "leyendas_carreras.txt"
SEMILLA = "al-segundo-palo/quien-es/2"
CLAVE = "segundopalo"
DESDE = dt.date(2026, 12, 22)      # primer día: uno de Primera; el siguiente, leyenda, y así
DIAS, MARGEN = 120, 60             # se alarga hasta 120 días cuando quedan menos de 60

PUESTOS = ["Portero", "Central", "Lateral derecho", "Lateral izquierdo", "Mediocentro defensivo", "Centrocampista",
           "Mediapunta", "Interior derecho", "Interior izquierdo", "Extremo derecho", "Extremo izquierdo", "Delantero",
           "Extremo"]

# continente de cada país que sale en las fichas (América, una; Turquía, Rusia y el Cáucaso, con Europa)
CONTINENTES = {
    "Europa": "Albania Alemania Andorra Armenia Austria Bélgica Bosnia_y_Herzegovina Chipre Croacia Dinamarca Escocia Eslovaquia "
              "Eslovenia España Finlandia Francia Gales Georgia Grecia Hungría Inglaterra Irlanda Irlanda_del_Norte Islandia Italia "
              "Kosovo Macedonia_del_Norte Montenegro Noruega Países_Bajos Polonia Portugal Reino_Unido República_Checa Rumanía "
              "Rusia Serbia Suecia Suiza Turquía Ucrania",
    "África": "Angola Argelia Burkina_Faso Cabo_Verde Camerún Costa_de_Marfil Egipto Gabón Gambia Ghana Guinea Guinea_Ecuatorial "
              "Guinea-Bisáu Kenia Malí Marruecos Mauritania Mozambique Nigeria República_Democrática_del_Congo Senegal Sierra_Leona "
              "Sudáfrica Togo Túnez",
    "América": "Argentina Bolivia Brasil Canadá Chile Colombia Costa_Rica Cuba Ecuador Estados_Unidos Honduras Martinica México "
               "Panamá Paraguay Perú República_Dominicana Uruguay Venezuela",
    "Asia": "Catar China Corea_del_Sur Filipinas Indonesia Irán Israel Japón Uzbekistán",
    "Oceanía": "Australia Nueva_Zelanda",
}
CONTINENTE = {p.replace("_", " "): c for c, ps in CONTINENTES.items() for p in ps.split()}


def paises(nac: str) -> list[str]:
    """«España, Francia y Gabón» → tres países («Bosnia y Herzegovina» es uno solo)."""
    if not nac:
        return []
    s = nac.replace("Bosnia y Herzegovina", "Bosnia_y_Herzegovina").replace(" y ", ", ").replace(" e ", ", ")
    return [p.strip().replace("_", " ") for p in s.split(",") if p.strip()]


def _goles(x: dict, temporada: str) -> int:
    return sum(t.get("gol", 0) for t in x.get("tr", []) if t["t"] == temporada and t["l"] == "P")


def _suma(x: dict, temporada: str, k: str) -> int:
    return sum(t.get(k, 0) for t in x.get("tr", []) if t["t"] == temporada and t["l"] == "P")


# filiales cuyo nombre no dice de quién son
FILIAL_DE = {"basconia": "athletic", "bilbao athletic": "athletic", "atlético malagueño": "málaga", "recreativo granada": "granada",
             "español b": "espanyol", "rayo cantabria": "racing"}
# nombres largos de la fuente, como se dicen
NOMBRES = {"Clube de Regatas do Flamengo": "Flamengo", "Association de la Jeunesse Auxerroise": "Auxerre", "Unione Sampdoria": "Sampdoria",
           "Girondins de Burdeos": "Burdeos", "Girondins de Bordeaux II": "Burdeos II",
           "Sporting de Portugal": "Sporting CP", "Vitória de Guimarães": "Vitória", "Stade Rennais": "Rennes",
           "Wolverhampton Wanderers": "Wolverhampton", "Brighton & Hove Albion": "Brighton", "Bayer Leverkusen": "Leverkusen",
           "Olimpija de Liubliana": "Olimpija",
           "Colo Colo de Futebol e Regatas": "Colo-Colo",
           "Sociedade Esportiva Palmeiras": "Palmeiras",
           "Stade Malherbe Caen": "Caen",
           "Borussia Dortmund": "Dortmund",
           "Club Estudiantes de La Plata": "Estudiantes (LP)",
           "Estudiantes de La Plata": "Estudiantes (LP)",
           "Vitória de Guimaraes": "Vitória",
           "Newcastle United": "Newcastle",
           "Monagas Sport Club": "Monagas",
           "F. K. Partizan Belgrado": "Partizan",
           "Estrella Roja de Belgrado": "Estrella Roja",
           "Defensor Sporting Club": "Defensor Sporting",
           "FK Shajtar Donetsk": "Shajtar",
           "FK Rabotnički": "Rabotnički",
           "HNK Gorica": "Gorica",
           "AJ Auxerre": "Auxerre",
           "OGC Niza": "Niza",
           "OGC Nice II": "Niza II",
           "Angers SCO": "Angers",
           "Le Havre AC": "Le Havre",
           "RFC Seraing": "Seraing",
           "Royal Antwerp": "Amberes",
           "Internazionale": "Inter",
           "PSV Eindhoven": "PSV",
           "NEC Nijmegen": "NEC",
           "VfB Stuttgart": "Stuttgart",
           "Eintracht Frankfurt": "Eintracht",
           "Stade de Reims": "Reims",
           "Sochaux-Montbéliard": "Sochaux",
           "Leicester City": "Leicester",
           "Birmingham City": "Birmingham",
           "Norwich City": "Norwich",
           "Ipswich Town": "Ipswich",
           "Charlton Athletic": "Charlton",
           "Bolton Wanderers": "Bolton",
           "Preston North End": "Preston",
           "Tranmere Rovers": "Tranmere",
           "Hereford United": "Hereford",
           "Cheltenham Town": "Cheltenham",
           "Milton Keynes Dons": "MK Dons",
           "Club Social y Deportivo Defensa y Justicia": "Defensa y Justicia",
           "Clube Desportivo Primeiro de Agosto": "Primeiro de Agosto",
           "Orlando City Soccer Club": "Orlando City",
           "Lokomotiv Moscow": "Lokomotiv de Moscú",
           "Peña Deportiva Santa Eulalia": "Peña Deportiva",
           "Unión Balompédica Conquense": "Conquense",
           "Club Polideportivo Ejido": "Poli Ejido",
           "Llaneros S.A": "Llaneros",
           "Pistoiese 1921": "Pistoiese",
           "Associació Esportiva Prat": "Prat",
           "Admira Wacker Mödling": "Admira Wacker",
           "RC Celta Fortuna": "Celta Fortuna",
           "Real Betis B": "Betis B",
           "Deportivo B": "Dépor B",
           "Español B": "Espanyol B",
           "Villarreal \"C\"": "Villarreal C",
           "Recreativo de Huelva": "Recreativo",
           "Tianjin Jinmen Tiger": "Tianjin",
           "Yokohama F. Marinos": "Yokohama Marinos",
           "Linares Deportivo": "Linares",
           "New York Pancyprian-Freedoms": "NY Pancyprian",
           "Leeds United": "Leeds", "Borussia Mönchengladbach": "Mönchen\u00adgladbach"}
CLUB_GRANDE = {"t-real-madrid": 45, "t-barcelona": 45, "t-atletico-de-madrid": 30, "t-athletic-club": 12, "t-real-betis": 12,
               "t-sevilla": 12, "t-valencia": 12, "t-real-sociedad": 12, "t-villarreal": 12}


def _nucleo(nombre: str) -> str:
    """«Real Madrid Castilla», «Real Madrid» → «madrid»: para saber si un filial es del mismo club que un primer equipo."""
    n = nombre.lower().strip()
    if n in FILIAL_DE:
        return FILIAL_DE[n]
    n = re.sub(r"\s+(b|c|\"c\"|ii|atlètic|promesas|castilla|mestalla|vetusta|fortuna|ilicitano|métropole)$", "", n)
    n = re.sub(r"(?<=\w) atlético$", "", n)
    return " ".join(w for w in n.split() if w not in ("cf", "fc", "rc", "cd", "ud", "sd", "real", "club", "de", "rcd"))


def _etapas(rc: list) -> list:
    """La trayectoria ordenada: [desde, hasta, club, escudo, siglas, tipo, núcleo del nombre]. La de ahora, la última."""
    out = []
    for r in rc:
        t = r.get("t") or ""
        n = (r.get("nh") or r.get("n") or "").strip()
        if re.search(r"(?i)juvenil|cantera|academy|academia|men's soccer", n + " " + (r.get("n") or "")):
            t = "can"
        elif not t and (r.get("n") or "").lower() in FILIAL_DE:
            t = "fil"
        sg = r.get("sg") or "".join(w[0] for w in n.split() if w[0].isupper())[:3] or n[:3].upper()
        out.append([r.get("d"), r.get("h"), n, r.get("c") or "", sg, t, _nucleo(r.get("n") or n)])
        out[-1][2] = NOMBRES.get(n, n)
    out.sort(key=lambda e: (e[5] == "hoy", e[0] or 0, e[5] == "ces", e[1] or 9999))
    return out


def _visibles(etapas: list) -> list:
    """Las etapas que cuentan: sin cantera, sin el filial de un primer equipo que ya está y sin las que no tienen año de
    llegada (el principio de la carrera)."""
    mayores = [e for e in etapas if e[5] not in ("can", "fil")]
    nucleos, escudos = {e[6] for e in mayores}, {e[3] for e in mayores if e[3]}
    return [e for e in etapas if not (e[5] == "can" or (e[5] != "hoy" and not e[0])
                                      or (e[5] == "fil" and (e[6] in nucleos or e[3] in escudos)))]


def _fila(etapas: list) -> list:
    """Los clubes que se enseñan; el mismo dos veces seguidas, en una sola etapa."""
    out: list = []
    for e in _visibles(etapas):
        if out and out[-1][2] == e[2]:
            a = out[-1]
            out[-1] = [a[0], None if e[5] == "hoy" else max(a[1] or 0, e[1] or 0) or None, a[2], e[3] or a[3], a[4],
                       e[5] if e[5] == "hoy" or a[5] == e[5] else "", a[6]]
        else:
            out.append(list(e))
    return out


def _rara(x: dict, etapas: list, hoy: dt.date) -> str | None:
    """Por qué no puede ser el escondido (datos incompletos o sin sentido); None si vale. Los huecos de hasta dos años,
    el principio que falte, las cesiones dentro de los años del dueño y tener un solo club no descartan."""
    b = x.get("b") or {}
    for k in ("nac", "nfl", "fn", "cm", "rc"):
        if not b.get(k):
            return "falta " + k
    if not x.get("p"):
        return "sin puesto"
    if any(p not in CONTINENTE for p in paises(b["nac"])):
        return "país sin continente"
    nacido = int(b["fn"][:4])
    if not 15 <= hoy.year - nacido <= 45 or not 155 <= b["cm"] <= 210:
        return "edad o altura raras"
    actuales = [e for e in etapas if e[5] == "hoy"]
    if len(actuales) != 1 or not actuales[0][0]:
        return "sin club actual claro"
    if actuales[0][3] != x["c"]:
        return "el club de ahora no cuadra"
    vis = _visibles(etapas)
    for d, h, n, c, sg, t, nu in vis:
        if not n:
            return "club sin nombre"
        if t != "hoy" and (not h or h < d):
            return "etapa sin final o con los años cruzados"
        if d > hoy.year or (h or 0) > hoy.year + 1 or d - nacido < 5:
            return "años imposibles"
    firmes = [e for e in vis if e[5] in ("", "hoy")]
    for i, p in enumerate(firmes):
        for q in firmes[i + 1:]:
            if p[6] != q[6] and min(p[1] or hoy.year, q[1] or hoy.year) - max(p[0], q[0]) >= 2:
                return "dos clubes a la vez sin cesión"
    # huecos: desde el primer club que se enseña; la cantera y los filiales también tapan años
    primero, hasta = min(e[0] for e in vis), None
    for e in sorted((e for e in etapas if e[0]), key=lambda e: e[0]):
        d, h, t = e[0], e[1], e[5]
        if hasta is not None and d > primero and d > hasta + 2:
            return "hueco de más de dos años"
        hasta = max(hasta or 0, h or (hoy.year if t == "hoy" else d))
    if len(_fila(etapas)) > 14:
        return "demasiados clubes"
    return None


def _primera(x: dict) -> int:
    return sum(t.get("min", 0) for t in x.get("tr", []) if t["l"] == "P")


def _conocido(x: dict, temporada: str) -> bool:
    minutos = _suma(x, temporada, "min")
    absoluta = bool(((x.get("b") or {}).get("sx") or {}).get("a"))
    return ((absoluta and minutos >= 450) or _goles(x, temporada) >= 5 or (_primera(x) >= 5000 and minutos >= 600))


def _fama(x: dict, temporada: str) -> float:
    """Para ordenar los primeros días: club, selección (la española se conoce más), goles y nota de este año y
    temporadas en Primera."""
    absoluta = ((x.get("b") or {}).get("sx") or {}).get("a")
    seleccion = 20 + 0.2 * min(absoluta.get("pj") or 0, 100) if absoluta else 0
    if "España" in paises((x.get("b") or {}).get("nac")):
        seleccion += 20
    nota = 30 * max((x.get("nm") or 6.3) - 6.3, 0)
    return seleccion + nota + 4 * _goles(x, temporada) + _primera(x) / 500 + 4 * CLUB_GRANDE.get(x["s"], 0) / 2


# ---------------------------------------------------------------------------------------------------- las leyendas
# los clubes españoles que han jugado en Primera: identificador en la fuente → (nombre corto, «el …», nombre del escudo)
CLUBES = {
    "Q8682": ("Madrid", "el Madrid", "Real Madrid"), "Q7156": ("Barça", "el Barça", "Barcelona"),
    "Q8701": ("Atlético", "el Atlético", "Atlético de Madrid"), "Q8687": ("Athletic", "el Athletic", "Athletic Club"),
    "Q10333": ("Valencia", "el Valencia", "Valencia"), "Q10329": ("Sevilla", "el Sevilla", "Sevilla"),
    "Q8723": ("Betis", "el Betis", "Real Betis"), "Q10315": ("Real Sociedad", "la Real Sociedad", "Real Sociedad"),
    "Q8760": ("Dépor", "el Dépor", "Deportivo"), "Q10308": ("Zaragoza", "el Zaragoza", "R. Zaragoza"),
    "Q12297": ("Villarreal", "el Villarreal", "Villarreal"), "Q8780": ("Espanyol", "el Espanyol", "Espanyol"),
    "Q8749": ("Celta", "el Celta", "Celta de Vigo"), "Q8835": ("Mallorca", "el Mallorca", "Mallorca"),
    "Q12278": ("Sporting", "el Sporting", "Sporting Gijón"), "Q271574": ("Oviedo", "el Oviedo", "Real Oviedo"),
    "Q12236": ("Racing", "el Racing", "Racing"), "Q216661": ("Tenerife", "el Tenerife", "Tenerife"),
    "Q10319": ("Valladolid", "el Valladolid", "Valladolid"), "Q11979": ("Las Palmas", "Las Palmas", "Las Palmas"),
    "Q8857": ("Málaga", "el Málaga", "Málaga"), "Q10286": ("Osasuna", "Osasuna", "Osasuna"),
    "Q576285": ("Albacete", "el Albacete", "Albacete"), "Q223620": ("Alavés", "el Alavés", "Alavés"),
    "Q460448": ("Cádiz", "el Cádiz", "Cádiz"), "Q929753": ("Compostela", "el Compostela", "Compostela"),
    "Q770740": ("Eibar", "el Eibar", "Eibar"), "Q8806": ("Getafe", "el Getafe", "Getafe"),
    "Q11971": ("Huesca", "el Huesca", "Huesca"), "Q8823": ("Levante", "el Levante", "Levante"),
    "Q697353": ("Salamanca", "el Salamanca", "Salamanca"), "Q10300": ("Rayo", "el Rayo", "Rayo Vallecano"),
    "Q10407": ("Almería", "el Almería", "Almería"), "Q10512": ("Elche", "el Elche", "Elche"),
    "Q8812": ("Granada", "el Granada", "Granada"), "Q856119": ("Leganés", "el Leganés", "Leganés"),
    "Q12249": ("Recreativo", "el Recreativo", "Huelva"), "Q11963": ("Hércules", "el Hércules", "Hércules"),
    "Q743557": ("Castellón", "el Castellón", "Castellón"), "Q10499": ("Córdoba", "el Córdoba", "Córdoba"),
    "Q12230": ("Murcia", "el Murcia", "Murcia"), "Q12158": ("Numancia", "el Numancia", "Numancia"),
    "Q257984": ("Nàstic", "el Nàstic", "Gimnàstic"), "Q657865": ("Logroñés", "el Logroñés", "Logroñés"),
    "Q837218": ("Lleida", "el Lleida", "Lleida"), "Q856416": ("Mérida", "el Mérida", "Mérida"),
    "Q917025": ("Mérida", "el Mérida", "Mérida"), "Q124518": ("CD Málaga", "el CD Málaga", "Málaga"),
    "Q852079": ("Burgos", "el Burgos", "Burgos"), "Q4998669": ("Burgos", "el Burgos", "Burgos"),
    "Q732742": ("Extremadura", "el Extremadura", "Extremadura"), "Q856083": ("Condal", "el Condal", "Condal"),
    "Q837183": ("Jaén", "el Jaén", "Jaén"), "Q12260": ("Sabadell", "el Sabadell", "Sabadell"),
    "Q726810": ("Real Unión", "el Real Unión", "Real Unión"), "Q856024": ("Europa", "el Europa", "Europa"),
    "Q582342": ("Cultural", "la Cultural", "Cultural Leonesa"), "Q12308": ("Xerez", "el Xerez", "Xerez"),
}
# los nombres de país de la fuente que aquí se dicen de otra manera
PAIS = {"Reino de los Países Bajos": "Países Bajos", "República Popular China": "China", "Chequia": "República Checa",
        "República de Irlanda": "Irlanda", "República de Macedonia": "Macedonia del Norte", "Reino de Dinamarca": "Dinamarca",
        "República Socialista Federal de Yugoslavia": "Yugoslavia", "República Federal Socialista de Yugoslavia": "Yugoslavia",
        "Reino de Yugoslavia": "Yugoslavia", "Serbia y Montenegro": "Serbia", "Unión Soviética": "Rusia",
        "Imperio ruso": "Rusia", "Checoslovaquia": "República Checa", "Alemania Occidental": "Alemania",
        "República Federal de Alemania": "Alemania", "Estados Unidos de América": "Estados Unidos", "Reino de Italia": "Italia",
        "Reino de Hungría": "Hungría", "República Popular de Hungría": "Hungría", "España franquista": "España",
        "Segunda República Española": "España", "Reino de España": "España", "Francia metropolitana": "Francia",
        "República de Guinea": "Guinea", "Zaire": "República Democrática del Congo", "Rumania": "Rumanía", "Mali": "Malí",
        "República Federativa Socialista de Yugoslavia": "Yugoslavia", "Comunidad de Estados Independientes": "Rusia"}
CONTINENTE.update({"Yugoslavia": "Europa", "Bulgaria": "Europa", "Liberia": "África", "Surinam": "América",
                   "Trinidad y Tobago": "América", "Jamaica": "América", "Luxemburgo": "Europa", "Estonia": "Europa",
                   "Letonia": "Europa", "Lituania": "Europa", "Bielorrusia": "Europa", "El Salvador": "América"})
# el nombre corto de data/leyendas_carreras.txt → el nombre con el que está guardado el escudo (crests y escudos_fuera).
# Solo si es el mismo club: un parecido no vale (Sockers no es San Diego FC, Al-Ahli de Doha no es el saudí).
ESCUDO = {
    "PSG": "PSG", "Inter Miami": "Inter Miami CF", "Al-Nassr": "Al Nassr", "Milan": "Milan", "Oporto": "FC Porto",
    "Burdeos": "Bordeaux", "Melbourne City": "Melbourne City FC", "New York City": "New York City FC", "Inter": "Internazionale",
    "Ajax": "Ajax Amsterdam", "Lyon": "Lyon", "Al-Ittihad": "Al Ittihad", "Al-Hilal": "Al Hilal", "Feyenoord": "Feyenoord Rotterdam",
    "Fenerbahçe": "Fenerbahce", "Tottenham": "Tottenham Hotspur", "Bayern": "Bayern Munich", "Roma": "AS Roma",
    "Groningen": "FC Groningen", "Adelaide United": "Adelaide United FC", "Cartagena": "FC Cartagena",
    "Chicago Fire": "Chicago Fire FC", "Los Ángeles FC": "LAFC", "Wolverhampton": "Wolverhampton Wanderers",
    "West Ham": "West Ham United", "Mónaco": "AS Monaco", "Marsella": "Marseille", "Basilea": "FC Basel", "Al-Shabab": "Al Shabab",
    "Brighton": "Brighton & Hove Albion", "Brøndby": "Brøndby IF", "Beşiktaş": "Besiktas", "West Bromwich": "West Bromwich Albion",
    "Western Sydney": "Western Sydney Wanderers FC", "Austria Viena": "Austria Vienna", "Malmö": "Malmö FF", "Newcastle": "Newcastle United",
    "Rennes": "Stade Rennais", "Orlando City": "Orlando City SC", "New York Red Bulls": "Red Bull New York", "Swansea": "Swansea City",
    "Colo-Colo": "Colo Colo", "Den Bosch": "FC Den Bosch", "Hamburgo": "Hamburg SV", "Colonia": "FC Cologne",
    "Spartak de Moscú": "Spartak Moscow", "Estrasburgo": "Strasbourg", "CSKA Moscú": "CSKA Moscow", "Fakel": "Fakel Voronezh",
    "Blackburn": "Blackburn Rovers", "Ferencváros": "Ferencvaros", "Zúrich": "FC Zürich", "İstanbul Başakşehir": "Istanbul Basaksehir",
    "Yokohama Marinos": "Yokohama F. Marinos", "1860 Múnich": "TSV 1860 Munich", "Kansas City": "Sporting Kansas City", "Dallas": "FC Dallas",
    "Leicester": "Leicester City", "Niza": "Nice", "Newell’s": "Newell's Old Boys", "Atlético Mineiro": "Atlético-MG",
    "Pumas": "Pumas UNAM", "Vélez": "Vélez Sarsfield", "Estudiantes": "Estudiantes de La Plata", "Instituto": "Instituto (Córdoba)",
    "Standard Lieja": "Standard Liege", "Bolton": "Bolton Wanderers", "Preston": "Preston North End", "Nàstic": "Gimnàstic de Tarragona",
}
# cómo se llama en la lista (data/leyendas_lista.txt) el club que en CLUBES lleva el nombre corto
DE_LA_LISTA = {"Real Madrid": "Madrid", "Barcelona": "Barça", "Atlético de Madrid": "Atlético", "Real Betis": "Betis",
               "Deportivo": "Dépor"}


# el país con el que se le recuerda, cuando la fuente pone otro delante (Marcelo, con bandera de España) o uno que no es
SELECCION = {"Marcelo": ["Brasil"], "Diego Costa": ["España", "Brasil"], "Ivan Rakitić": ["Croacia"], "Frédéric Kanouté": ["Malí"],
             "Alfredo Di Stéfano": ["Argentina", "España"], "Ladislao Kubala": ["Hungría", "España"], "Davor Šuker": ["Croacia"],
             "Predrag Mijatović": ["Montenegro"], "Milinko Pantić": ["Serbia"],
             "Miroslav Đukić": ["Serbia"], "Robert Prosinečki": ["Croacia"], "Ariel Ibagaza": ["Argentina"], "Vicente Engonga": ["España"],
             "Donato": ["Brasil", "España"], "Catanha": ["Brasil", "España"], "Juan Antonio Pizzi": ["España", "Argentina"]}


def _llano(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).lower()


def _siglas(n: str) -> str:
    s = "".join(w[0] for w in re.split(r"[\s-]+", n) if w[:1].isupper())[:3]
    return s if len(s) > 1 else n[:3].upper()


def carreras() -> list:
    """Las carreras repasadas a mano (data/leyendas_carreras.txt), de más a menos conocidas: [(nombre, [(club, año en que
    llegó, año en que se fue o None si sigue)])]. Solo estas leyendas pueden salir escondidas."""
    def año(a: str) -> int:           # de 40 para arriba, 19xx; y un 20xx que aún no ha llegado es también 19xx («39»)
        return int(a) + (1900 if int(a) >= 40 or 2000 + int(a) > DESDE.year + 1 else 2000)
    out = []
    for ln in CARRERAS.read_text(encoding="utf-8").splitlines():
        if not ln.strip() or ln.startswith("#"):
            continue
        nombre, resto = ln.split("|")
        etapas = []
        for trozo in resto.split(">"):
            m = re.fullmatch(r"(.+?)\s+(\d\d)(-(\d\d)?)?", trozo.strip())
            if not m:
                raise ValueError(f"data/leyendas_carreras.txt, {nombre.strip()}: no se entiende «{trozo.strip()}»")
            d = año(m[2])
            etapas.append((m[1], d, d if not m[3] else año(m[4]) if m[4] else None))
        out.append((nombre.strip(), etapas))
    return out


def _de_primera(club: str, desde: int) -> str | None:
    """El nombre del escudo de un club español que ha estado en Primera, o None. El Burgos y el Extremadura de ahora son
    otros clubes que los que jugaron en Primera."""
    if (club == "Burgos" and desde >= 1995) or (club == "Extremadura" and desde >= 2007):
        return None
    return next((n for c, _, n in CLUBES.values() if c == club), None)


def _escudo_de(club: str, desde: int) -> tuple[str, str]:
    """(identificador, data URI) del escudo de un club de una carrera, o ("", "") y va con sus siglas."""
    nuestro = _de_primera(club, desde)
    if nuestro in crests.load():
        return "x-" + crests.tslug(nuestro)[2:], crests.load()[nuestro]
    if club == "Burgos":
        guardado = "Burgos"
    elif club == "Extremadura":
        guardado = "Extremadura UD" if desde >= 2007 else ""
    else:
        guardado = ESCUDO.get(club, club)
    for fuente in (crests.load_fuera(), crests.load()):
        if guardado in fuente:
            return "f-" + crests.tslug(guardado)[2:], fuente[guardado]
    return "", ""


def _leyenda(e: dict, carrera: list | None, orden: int) -> dict:
    """Lo que se sabe de una leyenda. De la fuente, nacimiento, altura y país; el club que se enseña, el de nuestra lista.
    Con carrera repasada puede salir escondida; sin ella solo se puede probar, y ni eso si la fuente no tiene ninguna
    etapa en ese club (así caen los homónimos)."""
    nacido = int(e["fn"][:4])
    corto = DE_LA_LISTA.get(e["club"], e["club"])
    club = next(n for c, _, n in CLUBES.values() if c == corto)
    nac = SELECCION.get(e["n"]) or [PAIS.get(p, p) for p in (e["dep"] or e["nac"])]
    nac = list(dict.fromkeys(p for p in nac if p in CONTINENTE))
    cm = e["cm"] if 155 <= e["cm"] <= 210 else 0
    x = {"q": e["q"], "n": e["n"], "fn": e["fn"], "pos": PUESTOS.index(e["pos"]), "nac": nac, "cm": cm, "club": club,
         "fila": [], "paso": [], "de": None, "a": None, "clubes": None, "falta": None, "fuera": None,
         "fama": e["enlaces"] + (25 if "España" in nac else 0)}
    if carrera is None:
        clubes, en_el_suyo = set(), False
        for s in e["etapas"]:
            c = CLUBES.get(s["q"])
            if not c or s["sel"]:
                continue
            en_el_suyo = en_el_suyo or c[2] == club
            d, h = s["d"], s["h"]
            if d and not (h is not None and h - nacido <= 18) and d - nacido <= 42:
                clubes.add(c[0])
        x["clubes"] = len(clubes) or None
        x["fuera"] = ("sin ninguna etapa en " + corto + " en la fuente" if not en_el_suyo else
                      "sin altura" if not cm else "sin país" if not nac else None)
        x["falta"] = "no está en data/leyendas_carreras.txt"
        return x
    primera = [(c, d, h) for c, d, h in carrera if _de_primera(c, d)]
    x["clubes"] = len({c for c, _, _ in primera})
    x["paso"] = sorted({crests.tslug(_de_primera(c, d)) for c, d, _ in primera})
    x["de"] = min((d for _, d, _ in primera), default=None)
    x["a"] = None if any(h is None for _, _, h in primera) else max((h for _, _, h in primera), default=None)
    x["fila"] = [[d, h, c, _escudo_de(c, d)[0], _siglas(c), ""] for c, d, h in carrera]
    x["falta"] = "sin altura" if not cm else "sin país" if not nac else None
    x["fuera"] = x["falta"]                       # sin esos datos no hay casillas que comparar: tampoco se prueba
    x["fama"] = 2000 - orden                      # la fama es el orden del fichero
    return x


def _las_leyendas(activos: list) -> tuple[dict, dict, dict, dict]:
    """(la liga «L», escudos, banderas, {pid: por qué no puede salir o no está})."""
    orden = {n: (i, c) for i, (n, c) in enumerate(carreras())}
    fichas, fuera, equipos, jug, cr, bd = {}, {}, {}, [], {}, {}
    for e in json.loads(LEYENDAS.read_text(encoding="utf-8"))["j"]:
        if _en_activo(e, activos):
            continue
        i, carrera = orden.get(e["n"], (0, None))
        x = _leyenda(e, carrera, i)
        pid = "L" + x["q"][1:]
        if x["fuera"]:
            fuera[pid] = f"{x['n']}: {x['fuera']}"
            continue
        club = x["club"]
        clave = crests.tslug(club)
        corto, eh = next((c, a) for c, a, n in CLUBES.values() if n == club)
        cid, uri = _escudo_de(corto, 1980)
        if uri:
            cr[cid] = uri
        equipos.setdefault(clave, [corto, corto, eh, cid, _siglas(corto)])
        fl = banderas.codigo(x["nac"][0])
        if fl:
            bd[fl] = banderas.uri(fl)
        jug.append([pid, x["n"], clave, x["pos"], x["nac"], fl, x["fn"], x["cm"], x["clubes"], round(x["fama"])])
        for c, d, _ in carrera or []:
            cid2, uri2 = _escudo_de(c, d)
            if uri2:
                cr[cid2] = uri2
        if not x["falta"]:
            fichas[pid] = {"de": x["de"], "a": x["a"], "fama": x["fama"], "fila": x["fila"], "paso": [(s, "") for s in x["paso"]]}
    return {"equipos": equipos, "j": jug, "fichas": fichas}, cr, bd, fuera


def _en_activo(e: dict, activos: list) -> bool:
    """¿Está hoy en una plantilla de Primera? (mismo nacimiento y algo del nombre, o el mismo nombre y año)."""
    palabras = set(_llano(e["n"]).split())
    for nombre, fn in activos:
        t = set(_llano(nombre).split())
        if fn == e["fn"] and palabras & t:
            return True
        if fn[:4] == e["fn"][:4] and palabras == t:
            return True
    return False


# ---------------------------------------------------------------------------------------------------- los datos
def _plantillas() -> tuple[str, dict]:
    ficheros = sorted((REPORTS / "jugadores").glob("20??-??.json"))
    if not ficheros:
        raise SystemExit("Falta reports/jugadores: compila antes el panel de Primera (python -m futbol report --rapido).")
    return ficheros[-1].stem, json.loads(ficheros[-1].read_text(encoding="utf-8"))


def datos(hoy: dt.date) -> dict:
    temporada, J = _plantillas()
    equipos, jug, fichas, fuera, activos = {}, [], {}, {}, []
    for pid, x in sorted((kv for kv in J["j"].items() if not kv[1].get("corta")), key=lambda kv: int(kv[0])):   # las fichas cortas, fuera del juego
        b = x.get("b") or {}
        equipos.setdefault(x["s"], [x["ek"], x["e"], x.get("eh") or x["e"], x["c"]])
        activos.append((x["n"], b.get("fn") or ""))
        pos = PUESTOS.index(x["p"]) if x.get("p") in PUESTOS else -1
        jug.append([pid, x["n"], x["s"], pos, paises(b.get("nac")), b.get("nfl") or "", b.get("fn") or "", b.get("cm") or 0,
                    _goles(x, temporada), _suma(x, temporada, "min")])
        if not _conocido(x, temporada):
            continue
        etapas = _etapas(b.get("rc") or [])
        motivo = _rara(x, etapas, hoy)
        if motivo:
            fuera[pid] = f"{x['n']}: {motivo}"
            continue
        fichas[pid] = {"pj": _suma(x, temporada, "pj"), "nm": x.get("nm"), "fama": _fama(x, temporada),
                       "fila": [e[:6] for e in _fila(etapas)], "paso": sorted({(e[3], e[5]) for e in etapas if e[3] and e[5] != "hoy"})}
    cr, bd = dict(J["cr"]), dict(J["bd"])
    P = {"equipos": equipos, "j": jug, "fichas": fichas}

    L, cr_l, bd_l, lfuera = _las_leyendas(activos)
    cr.update(cr_l)
    bd.update(bd_l)
    return {"ligas": {"P": P, "L": L}, "cr": cr, "bd": bd, "fuera": {"P": fuera, "L": lfuera}}


# ---------------------------------------------------------------------------------------------------- el calendario
FAMOSOS, SIN_REPETIR, POR_CLUB = 30, 90, 5
PRIMERAS = 36        # las leyendas de los primeros días salen de las primeras líneas de data/leyendas_carreras.txt


def clase(f: dt.date) -> str:
    """«P» (uno de Primera) o «L» (una leyenda): alternan desde el primer día."""
    return "P" if (f - DESDE).days % 2 == 0 else "L"


def _revuelve(obj) -> str:
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    k = CLAVE.encode()
    return base64.b64encode(bytes(b ^ k[i % len(k)] for i, b in enumerate(raw))).decode()


def _lee(s: str):
    k = CLAVE.encode()
    return json.loads(bytes(b ^ k[i % len(k)] for i, b in enumerate(base64.b64decode(s))).decode("utf-8"))


def calendario(D: dict, previo: dict | None, hoy: dt.date, dias: int = DIAS) -> dict:
    """{fecha: {pid, copia}}. La «copia» guarda la ficha del día por si el jugador deja de estar en los datos. Cada clase
    empieza por sus treinta más conocidos (las leyendas, treinta de las primeras líneas del fichero, y después se va
    abriendo de dos en dos). Nunca se cambia un día ya puesto."""
    cal = dict(previo or {})
    if not cal:
        hoy = max(hoy, DESDE)
    inicio = DESDE if not cal else max(DESDE, hoy)
    fin = max(hoy, DESDE) + dt.timedelta(days=dias)
    primeros = {}
    for letra in ("P", "L"):
        F = D["ligas"][letra]["fichas"]
        eq = {j[0]: j[2] for j in D["ligas"][letra]["j"]}
        cola, club = [], {}
        for pid in sorted(F, key=lambda p: (-F[p]["fama"], p)):
            if len(cola) == (PRIMERAS if letra == "L" else FAMOSOS):
                break
            if letra == "L" or club.get(eq[pid], 0) < POR_CLUB:
                cola.append(pid)
                club[eq[pid]] = club.get(eq[pid], 0) + 1
        for intento in range(500):       # barajados sin dos seguidos del mismo club
            random.Random(f"{SEMILLA}/primeros/{letra}/{intento}").shuffle(cola)
            if all(eq[a] != eq[b] for a, b in zip(cola[:FAMOSOS], cola[1:FAMOSOS])):
                break
        primeros[letra] = cola[:FAMOSOS]
    nuevo = not cal
    f = inicio
    while f < fin:
        k = f.isoformat()
        if k not in cal:
            letra = clase(f)
            L = D["ligas"][letra]
            F, por = L["fichas"], {j[0]: j for j in L["j"]}
            if not F:
                raise SystemExit("No hay nadie que pueda salir escondido.")
            turno = (f - DESDE).days // 2
            if nuevo and turno < len(primeros[letra]):
                pid = primeros[letra][turno]
            else:
                cerca = {v["pid"] for d in range(1 - SIN_REPETIR, SIN_REPETIR) if (v := cal.get((f + dt.timedelta(days=d)).isoformat()))}
                no_eq = {v["copia"]["j"][2] for d in (-2, 2) if (v := cal.get((f + dt.timedelta(days=d)).isoformat()))}
                veces: dict = {}
                for v in cal.values():
                    veces[v["pid"]] = veces.get(v["pid"], 0) + 1
                orden = sorted(F, key=lambda p: (-F[p]["fama"], p))
                if letra == "L":
                    orden = orden[:PRIMERAS + 2 * max(turno - FAMOSOS + 1, 0)]
                libres = sorted(p for p in orden if p not in cerca and por[p][2] not in no_eq)
                if not libres:           # antes que repetir a nadie, se repite club
                    libres = sorted(p for p in orden if p not in cerca)
                if not libres:           # con pocos: el que hace más que salió
                    ultima = {v["pid"]: fecha for fecha, v in sorted(cal.items()) if fecha < k}
                    libres = sorted(F, key=lambda p: (ultima.get(p, ""), p))[:1]
                menos = min(veces.get(p, 0) for p in libres)
                pid = random.Random(f"{SEMILLA}/{k}").choice([p for p in libres if veces.get(p, 0) == menos])
            cal[k] = {"pid": pid, "copia": {"j": por[pid], "ficha": F[pid], "equipo": L["equipos"][por[pid][2]]}}
        f += dt.timedelta(days=1)
    return dict(sorted(cal.items()))


def _al_dia(D: dict, hoy: dt.date, escribe: bool = True) -> dict:
    cal = {}
    if CALENDARIO.exists():
        cal = {k: _lee(v) for k, v in json.loads(CALENDARIO.read_text(encoding="utf-8"))["dias"].items()}
    if not cal or dt.date.fromisoformat(max(cal)) < hoy + dt.timedelta(days=MARGEN):
        cal = calendario(D, cal, hoy)
        if escribe:
            CALENDARIO.write_text(json.dumps({"dias": {k: _revuelve(v) for k, v in cal.items()}}, indent=0) + "\n", encoding="utf-8")
    return cal


# ---------------------------------------------------------------------------------------------------- los escudos
def _escudo(uri: str) -> str:
    """El escudo a 72 px en WebP, para que la página de los juegos pese poco."""
    from PIL import Image
    if not uri.startswith("data:image/") or uri.startswith("data:image/svg"):
        return uri
    im = Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1]))).convert("RGBA")
    im.thumbnail((72, 72))
    b = io.BytesIO()
    im.save(b, "WEBP", quality=88, method=6)
    out = "data:image/webp;base64," + base64.b64encode(b.getvalue()).decode()
    return out if len(out) < len(uri) else uri
