"""«¿Quién es?»: el juego diario de adivinar un futbolista (página propia, reports/quien-es/panel.html).

Hay un escondido cada día y alternan: uno de Primera de ahora y, al siguiente, una leyenda que pasó por Primera.

    datos()                    -> los de Primera (reports/jugadores) y las leyendas (data/leyendas.json; las
                                  que pueden salir, con su carrera en data/leyendas_carreras.txt)
    calendario(D, previo, hoy) -> fecha → escondido; se alarga solo y nunca cambia un día ya puesto (data/quien_es.json)
    build()                    -> compila la página        (python -m futbol quien-es)
    franja_html()              -> la franja de la Portada que lleva al juego

El calendario se guarda revuelto (el repositorio es público). Con LAB_QUIEN_PRUEBA=1 la página lleva además el
enganche `window.__quien` de las pruebas (.claude/skills/revision-panel/juega.js); la normal, nunca.
"""
from __future__ import annotations

import base64
import datetime as dt
import io
import json
import os
import random
import re
import unicodedata
from pathlib import Path
from zoneinfo import ZoneInfo

from . import banderas, config, crests, tema

REPORTS = config.ROOT / "reports"
SALIDA = REPORTS / "quien-es" / "panel.html"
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


def _las_leyendas(activos: list, colores: dict) -> tuple[dict, dict, dict, dict]:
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
            color = next((v for s, v in colores.items() if s == clave), "")
            fichas[pid] = {"de": x["de"], "a": x["a"], "k": color or COLOR.get(club, "#9a6a12"), "fama": x["fama"],
                           "fila": x["fila"], "paso": [(s, "") for s in x["paso"]]}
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
    colores = {}
    for pid, x in sorted(J["j"].items(), key=lambda kv: int(kv[0])):
        b = x.get("b") or {}
        equipos.setdefault(x["s"], [x["ek"], x["e"], x.get("eh") or x["e"], x["c"]])
        if x.get("k"):
            colores[x["s"]] = x["k"]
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
        fichas[pid] = {"pj": _suma(x, temporada, "pj"), "nm": x.get("nm"), "k": x.get("k") or "#12263a", "fama": _fama(x, temporada),
                       "fila": [e[:6] for e in _fila(etapas)], "paso": sorted({(e[3], e[5]) for e in etapas if e[3] and e[5] != "hoy"})}
    cr, bd = dict(J["cr"]), dict(J["bd"])
    P = {"equipos": equipos, "j": jug, "fichas": fichas}

    L, cr_l, bd_l, lfuera = _las_leyendas(activos, colores)
    cr.update(cr_l)
    bd.update(bd_l)
    return {"ligas": {"P": P, "L": L}, "cr": cr, "bd": bd, "fuera": {"P": fuera, "L": lfuera}}


COLOR = {"Deportivo": "#1d5fb4", "R. Zaragoza": "#2456a6", "Tenerife": "#3a6fc0", "Real Oviedo": "#1d5fb4", "Valladolid": "#5b2a86",
         "Sporting Gijón": "#c8102e", "Mallorca": "#c8102e", "Las Palmas": "#c99a00", "Cádiz": "#c99a00"}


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


# ---------------------------------------------------------------------------------------------------- la página
def _escudo(uri: str) -> str:
    """El escudo a 72 px en WebP, para que la página pese poco."""
    from PIL import Image
    if not uri.startswith("data:image/") or uri.startswith("data:image/svg"):
        return uri
    im = Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1]))).convert("RGBA")
    im.thumbnail((72, 72))
    b = io.BytesIO()
    im.save(b, "WEBP", quality=88, method=6)
    out = "data:image/webp;base64," + base64.b64encode(b.getvalue()).decode()
    return out if len(out) < len(uri) else uri


def pagina(D: dict, cal: dict, prueba: bool = False) -> str:
    cr, bd, ligas = set(), set(), {}
    for letra, L in D["ligas"].items():
        equipos, j, F = dict(L["equipos"]), list(L["j"]), dict(L["fichas"])
        hay = {x[0] for x in j}
        for f, v in cal.items():          # un escondido del calendario que ya no esté en los datos se sigue pudiendo jugar
            if clase(dt.date.fromisoformat(f)) != letra:
                continue
            p, c = v["pid"], v["copia"]
            if p not in hay:
                j.append(c["j"])
                hay.add(p)
            F.setdefault(p, c["ficha"])
            equipos.setdefault(c["j"][2], c["equipo"])
        for e in equipos.values():
            cr.add(e[3])
        for x in j:
            bd.add(x[5])
        for f in F.values():
            cr.update(e[3] for e in f["fila"] if e[3])
        ligas[letra] = {"equipos": equipos, "j": j,
                        "fichas": {p: {k: f[k] for k in ("pj", "nm", "k", "fila", "paso", "de", "a") if k in f} for p, f in F.items()}}
    E = {"ligas": ligas, "puestos": PUESTOS, "cont": CONTINENTE, "desde": DESDE.isoformat(),
         "ficha": config.PANEL_URLS["1"] + "#j-",
         "cr": {c: _escudo(D["cr"][c]) for c in sorted(cr) if c in D["cr"]},
         "bd": {b: D["bd"][b] for b in sorted(bd) if b in D["bd"]},
         "cal": _revuelve({k: v["pid"] for k, v in cal.items()}), "k": CLAVE}
    js = json.dumps(E, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return (PLANTILLA.replace("__MARCA__", tema.marca_svg("q-logo")).replace("__PORTADA__", config.PANEL_URLS["h"])
            .replace("__PRUEBA__", PRUEBA_JS if prueba else "").replace("__DATOS__", js))


PRUEBA_JS = """window.__quien = {
  estado: () => ({ modo: P.modo, liga: P.liga, pid: P.pid, i: P.i.slice(), fin: P.fin, ocupado }),
  elegir: (liga, pid) => { rondas[liga] = { modo: liga, liga, pid: String(pid), i: [], fin: 0 }; carga(liga); },
  comparar: (liga, a, b) => comparar(liga, L[liga].por[a], L[liga].por[b]).map(c => [c.e, c.d]),
  jugadores: liga => L[liga].j.map(j => [j.pid, j.n]),
  escondidos: liga => Object.keys(L[liga].F),
  calendario: () => Object.assign({}, CAL), texto
};"""


def build() -> str:
    hoy = dt.datetime.now(ZoneInfo("Europe/Madrid")).date()
    D = datos(hoy)
    cal = _al_dia(D, hoy)
    html = pagina(D, cal, prueba=os.environ.get("LAB_QUIEN_PRUEBA") == "1")
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    SALIDA.write_text(html, encoding="utf-8")
    return str(SALIDA)


# ---------------------------------------------------------------------------------------------------- la franja de la Portada
def franja_html(url: str) -> str:
    """La franja de «¿Quién es?» en la Portada: qué toca hoy lo calcula la página, con la hora de Madrid."""
    return FRANJA.replace("__URL__", url).replace("__DESDE__", DESDE.isoformat())


# franja fina bajo «El dato»; las clases llevan «qf-» para no chocar con nada de la Portada
FRANJA = r"""<a class="qf" href="__URL__" target="_top">
<svg class="qf-tz" viewBox="0 0 300 120" preserveAspectRatio="xMaxYMid slice" aria-hidden="true"><defs><filter id="qf-f" x="-5%" y="-5%" width="110%" height="110%"><feTurbulence type="fractalNoise" baseFrequency=".85" numOctaves="2" seed="4"/><feDisplacementMap in="SourceGraphic" scale="2.4"/></filter></defs>
<g filter="url(#qf-f)" fill="none" stroke="#f4ecd9" stroke-linecap="round" stroke-linejoin="round">
<path opacity=".3" stroke-width="2" d="M8 10H292M40 10V84H260V10M100 10V42H200V10M120 84Q150 108 180 84"/>
<path class="qf-fl" stroke="#f0b23e" stroke-width="3.5" stroke-dasharray="9 8" d="M42 70C70 116 150 110 182 86M170 86l13 -1 -5 12"/>
<g transform="translate(196 12) scale(.82)" stroke-width="3"><circle cx="35" cy="13" r="12"/><path d="M27 27Q35 34 43 27L60 34L69 54L57 60L52 49L53 76L17 76L18 49L13 60L1 54L10 34ZM17 76L53 76L57 97L40 99L35 85L30 99L13 97ZM21 99L18 119l-9 2M49 99L52 119l9 2"/><path stroke="#f0b23e" stroke-width="5" d="M27 46C27 37 44 37 44 46C44 53 35 52 35 61M35 69h.1"/></g></g></svg>
<span class="qf-tx"><b>¿Quién es?</b><span class="qf-l" data-qf>Un escondido cada día. Ocho intentos.</span></span>
<span class="qf-b">Jugar</span></a>
<style>
.qf { position:relative; display:flex; align-items:center; gap:16px; min-height:120px; margin:14px 0; padding:14px 22px 14px 24px; box-sizing:border-box; overflow:hidden; color:#fff; text-decoration:none; background:radial-gradient(130% 140% at 70% 0,#1f4768 0%,#12263a 60%,#0d1d2d 100%); border-bottom:4px solid #f0b23e; box-shadow:0 18px 34px -26px rgba(8,16,28,.8); animation:qf-entra .5s ease-out backwards; }
.qf-tz { position:absolute; top:0; right:130px; width:300px; height:100%; }
.qf-tx { position:relative; flex:1; min-width:0; display:flex; flex-direction:column; gap:4px; }
.qf-tx b { font:400 40px/1.15 'Anton','Arial Narrow',sans-serif; letter-spacing:.02em; text-transform:uppercase; color:#fff; white-space:nowrap; }
.qf-l { font:500 15px/1.4 'Libre Franklin',system-ui,sans-serif; color:#dbe4ee; }
.qf-b { position:relative; flex:none; display:flex; align-items:center; min-height:44px; padding:0 26px; background:#f0b23e; color:#12263a; font:400 18px/1 'Anton','Arial Narrow',sans-serif; letter-spacing:.06em; text-transform:uppercase; transition:transform .2s; }
.qf:hover .qf-b { transform:translateY(-2px); }
.qf:focus-visible { outline:3px solid #f0b23e; outline-offset:3px; }
.qf-fl { animation:qf-ve .7s ease-out .35s backwards; }
@keyframes qf-entra { from { opacity:0; transform:translateY(14px); } }
@keyframes qf-ve { from { opacity:0; } }
@media (max-width:700px) {
  .qf { flex-direction:column; align-items:flex-start; gap:8px; min-height:0; padding:8px 14px 10px; margin:12px 0; }
  .qf-tz { top:0; right:-30px; width:220px; height:100%; opacity:.85; }
  .qf-tx { flex:none; max-width:calc(100% - 82px); gap:1px; text-shadow:0 0 5px #12263a,0 0 9px #12263a; }
  .qf-tx b { font-size:32px; }
  .qf-l { font-size:13.5px; text-wrap:balance; }
  .qf-b { padding:0 24px; min-height:40px; font-size:16px; }
}
@media (prefers-reduced-motion:reduce) { .qf, .qf-fl { animation:none; } .qf-b { transition:none; } }
</style>
<script>(() => {
  const el = document.querySelector("[data-qf]"); if (!el) return;
  const p = {}; new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Madrid", year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(new Date()).forEach(x => p[x.type] = x.value);
  const n = Math.round((Date.parse(p.year + "-" + p.month + "-" + p.day) - Date.parse("__DESDE__")) / 864e5);
  el.textContent = n % 2 ? "Hoy, una leyenda de la Liga. Ocho intentos." : "Hoy, uno de Primera. Ocho intentos.";
})();</script>"""


PLANTILLA = r"""<meta charset="utf-8"><title>¿Quién es?</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Anton&family=Libre+Franklin:wght@400;500;600;700&family=Roboto+Condensed:wght@600;700&family=IBM+Plex+Sans:wght@400;500;600&family=Bebas+Neue&display=swap">
<style>
:root { --bg:#eaeff4; --surface:#fff; --fg:#14202b; --muted:#5a6673; --line:#dfe5ec; --line-2:#c7d0d9; --navy:#12263a; --ambar:#f0b23e;
  --ok:#1d7446; --casi:#f0b23e; --no:#586a80; --sombra:0 1px 0 rgba(18,38,58,.08), 0 14px 30px -22px rgba(18,38,58,.45);
  --titular:"Anton","Roboto Condensed","Arial Narrow",sans-serif; --texto:"Libre Franklin",system-ui,sans-serif;
  --etiqueta:"Roboto Condensed","Arial Narrow",sans-serif; --largo:"IBM Plex Sans","Libre Franklin",system-ui,sans-serif; color-scheme:light; }
html { background:var(--bg); }
body { margin:0; min-height:100vh; color:var(--fg); background-color:var(--bg); font:400 15px/1.45 var(--texto); -webkit-text-size-adjust:100%;
  background-image:linear-gradient(rgba(18,38,58,.045) 1px,transparent 1px),linear-gradient(90deg,rgba(18,38,58,.045) 1px,transparent 1px); background-size:44px 44px; }
*,*::before,*::after { box-sizing:border-box; }
[hidden] { display:none !important; }
button,input { font:inherit; color:inherit; }
button { cursor:pointer; -webkit-tap-highlight-color:transparent; }
:focus-visible { outline:3px solid var(--navy); outline-offset:2px; }
.q-sr { position:absolute; width:1px; height:1px; overflow:hidden; clip-path:inset(50%); white-space:nowrap; }
.q-wrap { max-width:1212px; margin:0 auto; padding:12px 0 36px; padding-left:max(16px,env(safe-area-inset-left,0px)); padding-right:max(16px,env(safe-area-inset-right,0px)); }

/* cabecera */
.q-top { display:flex; align-items:flex-end; justify-content:space-between; flex-wrap:wrap; gap:10px 24px; padding:0 0 10px; margin:0 0 14px; border-bottom:3px solid var(--navy); }
.q-marca { display:flex; align-items:center; gap:6px; white-space:nowrap; font:400 21px/1 "Bebas Neue",var(--titular); letter-spacing:.05em; text-transform:uppercase; color:var(--navy); }
.q-marca b { font-weight:400; color:#8a5a00; }
.q-logo { width:26px; height:auto; color:var(--navy); overflow:visible; }
.q-h { display:flex; align-items:center; flex-wrap:wrap; gap:4px 16px; margin-top:12px; }
h1 { display:flex; align-items:center; gap:12px; margin:0; white-space:nowrap; font:400 48px/1.1 var(--titular); letter-spacing:.01em; text-transform:uppercase; color:var(--navy); }
h1::before, h2::before { content:""; flex:none; width:9px; height:.78em; background:var(--ambar); transform:skewX(-16deg); }
.q-fecha { font:700 12px/1.2 var(--etiqueta); letter-spacing:.13em; text-transform:uppercase; color:var(--muted); }
.q-nav { display:flex; align-items:center; flex-wrap:wrap; gap:4px; }
.q-nav button { white-space:nowrap; min-height:44px; padding:0 14px; border:0; background:none; font:700 13.5px/1 var(--etiqueta); letter-spacing:.09em; text-transform:uppercase; color:var(--navy); border-bottom:3px solid transparent; transition:background-color .15s; }
.q-nav button:hover { background:#dbe3ec; }
.q-nav button[aria-pressed="true"] { background:var(--navy); color:#fff; border-bottom-color:var(--ambar); }
.q-nav .q-comob { margin-left:14px; display:inline-flex; align-items:center; gap:8px; text-decoration:none; }
.q-comob i { width:7px; height:7px; border-right:2px solid #8a5a00; border-bottom:2px solid #8a5a00; transform:translateY(-2px) rotate(45deg); transition:transform .2s; }
.q-comob[aria-expanded="true"] i { transform:translateY(1px) rotate(225deg); }

/* cómo se juega */
.q-como { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:0 22px; background:var(--surface); box-shadow:var(--sombra); border-left:4px solid var(--ambar); padding:10px 16px; margin:0 0 14px; }
.q-como > div { display:flex; gap:12px; align-items:center; min-width:0; }
.q-como p { margin:0; font:400 13.5px/1.4 var(--largo); text-align:justify; hyphens:auto; flex:1; }
.q-como .cas { width:48px; flex:none; }

/* dos columnas */
.q-grid { display:grid; grid-template-columns:minmax(0,480px) minmax(0,1fr); grid-template-areas:"izq jug"; gap:12px 22px; align-items:stretch; }
.q-izq { grid-area:izq; min-width:0; display:flex; flex-direction:column; gap:12px; } .q-jug { grid-area:jug; min-width:0; }
.q-pzc { flex:1 0 auto; display:flex; flex-direction:column; }

/* la pizarra */
.q-pz { position:relative; flex:1 0 300px; overflow:hidden; background:radial-gradient(130% 110% at 50% 0,#1f4768 0%,#12263a 58%,#0d1d2d 100%); box-shadow:0 18px 34px -24px rgba(8,16,28,.8); border-bottom:4px solid var(--ambar); }
.q-grid.acabada { align-items:start; }
.acabada .q-pzc { flex:none; } .acabada .q-pz { flex:none; aspect-ratio:600/440; }
.q-pz svg { position:absolute; inset:0; width:100%; height:100%; display:block; overflow:hidden; }
.q-pz .fondo { will-change:transform; }
.q-pz text { font:700 13px var(--etiqueta); fill:#f4ecd9; }
.q-balon { position:absolute; left:0; top:0; will-change:transform; }
.q-balon svg { position:static; }
.q-pase { position:absolute; left:calc(3% + 9px); top:14%; max-width:40%; text-wrap:balance; text-shadow:0 0 4px #12263a,0 0 7px #12263a; font:700 11px/1.45 var(--etiqueta); letter-spacing:.14em; text-transform:uppercase; color:#e6ecf2; }
.q-pie { margin:0; padding:7px 12px 8px; background:#0d1d2d; border-bottom:4px solid var(--ambar); text-align:center; font:400 20px/1.15 var(--titular); letter-spacing:.05em; text-transform:uppercase; color:#f4ecd9; }
.q-pie.entra { animation:q-sube .45s ease-out backwards; }
.q-pie:not([hidden]) ~ * { margin:0; }
.q-pzc.con-pie .q-pz { border-bottom:0; }
.tz { fill:none; stroke:#f4ecd9; stroke-linecap:round; stroke-linejoin:round; }
.dib { stroke-dasharray:1; animation:q-traza .45s ease-out backwards; }
.tz-g { transition:opacity .4s; }
.q-pz.fin .tz-g { opacity:.3; }
.q-pz.fin .tz-g.ultimo { opacity:1; }
.rec { animation:q-ve .3s ease-out .4s backwards; }
.red { transform-box:fill-box; transform-origin:50% 100%; }
.red.mueve { animation:q-red .7s ease-out backwards; }
.cami, .incog { transition:opacity .35s; } .cami { opacity:0; } .descubierto .cami { opacity:1; } .descubierto .incog { opacity:0; }
@keyframes q-traza { from { stroke-dashoffset:1; } to { stroke-dashoffset:0; } }
@keyframes q-ve { from { opacity:0; } }
@keyframes q-red { 0% { transform:none; } 22% { transform:scale(1.08,1.3); } 45% { transform:scale(.97,.9); } 68% { transform:scale(1.02,1.1); } 100% { transform:none; } }
@keyframes q-sube { from { opacity:0; transform:translateY(12px); } }

/* bloques */
.q-bloque { background:var(--surface); box-shadow:var(--sombra); padding:10px 12px; }
h2 { display:flex; align-items:center; gap:8px; margin:0 0 8px; font:400 18px/1.25 var(--titular); letter-spacing:.04em; text-transform:uppercase; color:var(--navy); }
h2::before { width:7px; }

/* la carrera en escudos: una sola fila */
.q-car { position:relative; list-style:none; margin:0; padding:0; display:flex; overflow-x:auto; overflow-y:hidden; scrollbar-width:none; }
.q-car::-webkit-scrollbar { display:none; }
.q-par { flex:1 0 50px; min-width:0; display:flex; flex-direction:column; align-items:center; gap:3px; text-align:center; position:relative; }
.q-par::before { content:""; position:absolute; top:36px; left:0; right:0; border-top:2px dashed var(--line-2); }
.q-par:first-child::before { left:50%; } .q-par:last-child::before { right:50%; }
.q-an { font:700 11px/1.2 var(--etiqueta); letter-spacing:.02em; color:var(--muted); white-space:nowrap; }
.q-disco { position:relative; width:40px; height:40px; display:grid; place-items:center; background:var(--navy); color:var(--ambar); font:400 21px/1 var(--titular); margin:2px 0; box-shadow:0 0 0 3px #fff; }
.q-par.vista .q-disco { background:#fff; box-shadow:0 0 0 1px var(--line-2), 0 0 0 4px #fff; color:var(--navy); }
.q-par.vista .q-disco img { width:32px; height:32px; object-fit:contain; }
.q-par.vista .q-disco em { font:700 12px var(--etiqueta); font-style:normal; letter-spacing:.04em; }
.q-par.hoy:not(.vista) .q-disco { background:var(--ambar); color:var(--navy); }
.q-par.gira .q-disco { animation:q-gira .55s cubic-bezier(.2,.8,.3,1.2) backwards; }
@keyframes q-gira { from { transform:rotateY(180deg) scale(1.2); } }
.q-nom { width:100%; padding:0 1px; font:500 11px/1.2 var(--texto); min-height:1.2em; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; overflow-wrap:break-word; hyphens:auto; }
.q-tag { font:700 10px/1.2 var(--etiqueta); min-height:12px; letter-spacing:.08em; text-transform:uppercase; color:#7a4f00; }
.q-fin .q-car { flex-wrap:wrap; justify-content:center; row-gap:10px; }
.q-fin .q-par { flex:0 0 calc(100% / var(--c,6)); }
.q-fin .q-nom { -webkit-line-clamp:3; }
.q-solo { display:none; }
.q-ayuda { margin:0 0 10px; padding:8px 11px; background:#fff; border-left:3px solid var(--ambar); box-shadow:0 8px 18px -14px rgba(8,16,28,.5); font:500 14px/1.45 var(--texto); }
.q-ayuda b { font-weight:700; }
.q-marca a { display:flex; align-items:center; gap:6px; color:inherit; text-decoration:none; }
.q-pista { margin:9px 0 0; padding-top:8px; border-top:1px solid var(--line); font:500 13px/1.45 var(--largo); color:var(--muted); }
.q-pista b { color:var(--navy); font-weight:600; }

/* buscador */
.q-bus { position:relative; margin:0 0 10px; scroll-margin-top:8px; }
.q-bus label { display:flex; justify-content:space-between; gap:12px; margin:0 0 5px; font:700 11.5px/1.2 var(--etiqueta); letter-spacing:.12em; text-transform:uppercase; color:var(--navy); }
.q-bus label span:last-child { color:var(--muted); white-space:nowrap; }
.q-bus input { display:block; width:100%; height:50px; padding:0 14px 0 44px; border:2px solid var(--navy); border-radius:0; background:#fff url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%2312263a' stroke-width='2.4'%3E%3Ccircle cx='10.5' cy='10.5' r='6.5'/%3E%3Cpath d='M15.5 15.5L21 21'/%3E%3C/svg%3E") 13px center/20px no-repeat; font-size:16px; -webkit-appearance:none; appearance:none; }
.q-bus input::placeholder { color:#5a6673; }
.q-bus input:focus { outline:none; box-shadow:0 4px 0 var(--ambar); }
.q-lista { position:absolute; z-index:20; left:0; right:0; top:100%; margin:6px 0 0; padding:0; list-style:none; max-height:360px; overflow-y:auto; overscroll-behavior:contain; background:#fff; border:2px solid var(--navy); box-shadow:0 22px 40px -18px rgba(8,16,28,.5); }
.q-lista li { display:flex; align-items:center; gap:12px; min-height:46px; padding:6px 12px; border-left:4px solid transparent; cursor:pointer; }
.q-lista li + li { border-top:1px solid var(--line); }
.q-lista li[aria-selected="true"] { background:#eaf0f6; border-left-color:var(--ambar); }
.q-lista img { width:28px; height:28px; object-fit:contain; flex:none; }
.q-lista b { flex:1; min-width:0; font-weight:600; line-height:1.25; }
.q-lista em { flex:none; width:28px; text-align:center; font:700 11px var(--etiqueta); font-style:normal; }
.q-lista span { flex:none; max-width:42%; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font:600 12px var(--etiqueta); letter-spacing:.05em; text-transform:uppercase; color:var(--muted); }
.q-lista li.q-nada { color:var(--muted); cursor:default; }

/* intentos */
.q-cab, .q-fila { display:grid; grid-template-columns:150px repeat(6,minmax(0,1fr)); gap:6px; }
.q-cab { margin:0 0 4px; font:700 10.5px/1.2 var(--etiqueta); letter-spacing:.11em; text-transform:uppercase; color:var(--muted); text-align:center; }
.q-cab span:first-child { text-align:left; }
.q-int { list-style:none; margin:0; padding:0; display:flex; flex-direction:column; gap:6px; }
.q-fila { align-items:stretch; }
.q-quien { min-width:0; display:flex; align-items:center; gap:8px; padding:0 8px; background:#fff; box-shadow:var(--sombra); font:600 13px/1.2 var(--texto); }
.q-quien i { flex:none; font:400 15px var(--titular); font-style:normal; color:#8a5a00; min-width:9px; }
.q-quien span { min-width:0; overflow-wrap:anywhere; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; }
.q-fila.vacia .q-quien { background:none; box-shadow:inset 0 0 0 1px var(--line-2); }
.q-fila.vacia .q-quien i { color:var(--muted); }
.q-fila.vacia .q-hueco { height:54px; box-shadow:inset 0 0 0 1px var(--line-2); }
.cas { position:relative; display:block; height:54px; padding:0; border:0; background:var(--line); perspective:300px; min-width:0; }
.cas .pal { position:absolute; inset:0; display:flex; flex-direction:column; align-items:center; justify-content:center; padding:10px 2px 0; color:#fff; background:var(--no); overflow:hidden; }
.cas.ok .pal { background:var(--ok); }
.cas.casi .pal { background:var(--casi); color:#14202b; }
.cas .pal::after { content:""; position:absolute; left:0; right:0; top:50%; border-top:1px solid rgba(0,0,0,.13); }
.cas.anim .pal { animation:q-paleta .34s cubic-bezier(.3,.7,.4,1.25) backwards; }
@keyframes q-paleta { from { transform:rotateX(-92deg); opacity:0; } 30% { opacity:1; } }
.cas .v { position:relative; z-index:1; font:400 25px/1 var(--titular); letter-spacing:.02em; }
.cas .t { position:relative; z-index:1; font:700 12px/1.1 var(--etiqueta); text-align:center; letter-spacing:.01em; }
.cas .pl { position:relative; z-index:1; display:grid; place-items:center; width:32px; height:32px; background:#fff; border-radius:50%; }
.cas .pl img { width:25px; height:25px; object-fit:contain; }
.cas .bn { position:relative; z-index:1; width:32px; height:23px; object-fit:cover; display:block; box-shadow:0 0 0 2px #fff; }
.cas .mas { position:absolute; z-index:2; left:3px; top:3px; font:700 10px/1 var(--etiqueta); }
.cas .mk { position:absolute; z-index:2; top:3px; right:3px; display:flex; gap:2px; }
.cas .mk svg { width:11px; height:11px; display:block; }
.q-leyenda { display:none; }
.q-tip { position:fixed; z-index:50; max-width:min(270px,calc(100vw - 32px)); padding:9px 12px; background:var(--navy); color:#fff; border-bottom:3px solid var(--ambar); font:500 13px/1.4 var(--largo); box-shadow:0 14px 30px -14px rgba(8,16,28,.6); pointer-events:none; animation:q-ve .15s backwards; }

/* la ficha del final */
.q-fin { margin:0 0 14px; perspective:3200px; scroll-margin-top:8px; }
.q-giro { position:relative; transform-style:preserve-3d; }
.q-giro.anim { animation:q-voltea .9s cubic-bezier(.3,.6,.2,1) backwards; }
@keyframes q-voltea { from { transform:rotateY(180deg) scale(.86); } 50% { transform:rotateY(90deg) scale(.84); } }
.q-cara, .q-dorso { backface-visibility:hidden; -webkit-backface-visibility:hidden; }
.q-dorso { position:absolute; inset:0; display:grid; place-items:center; transform:rotateY(180deg); background:var(--ambar); font:400 120px/1 var(--titular); color:var(--navy); box-shadow:inset 0 0 0 8px #fff; visibility:hidden; }
.q-giro.anim .q-dorso { visibility:visible; }
.q-cara { background:var(--surface); box-shadow:var(--sombra); border-top:5px solid var(--club,#12263a); padding:14px 18px 16px; }
.q-res { display:flex; justify-content:space-between; gap:10px; font:700 12px/1.2 var(--etiqueta); letter-spacing:.14em; text-transform:uppercase; color:#8a5a00; }
.q-res.mal { color:var(--muted); }
.q-quienf { display:flex; align-items:center; gap:14px; margin:8px 0 10px; }
.q-quienf > img { width:64px; height:64px; object-fit:contain; flex:none; }
.q-quienf h3 { margin:0; font:400 clamp(38px,5vw,60px)/1.1 var(--titular); letter-spacing:.01em; text-transform:uppercase; color:var(--navy); overflow-wrap:anywhere; }
.q-quienf p { margin:4px 0 0; display:flex; align-items:center; justify-content:flex-start; text-align:left; flex-wrap:wrap; gap:4px 10px; font:500 13.5px/1.3 var(--texto); color:var(--muted); }
.q-quienf p img { width:22px; height:16px; object-fit:cover; box-shadow:0 0 0 1px var(--line-2); }
.q-cifras { display:grid; grid-template-columns:repeat(var(--n,5),1fr); border-block:1px solid var(--line); margin:0 0 10px; }
.q-cifras div { padding:8px 4px; text-align:center; } .q-cifras div + div { border-left:1px solid var(--line); }
.q-cifras b { display:block; font:400 32px/1.15 var(--titular); color:var(--navy); }
.q-cifras.ley { grid-template-columns:repeat(3,minmax(0,1fr)) minmax(0,1.7fr); }
.q-cifras.ley div:last-child b { white-space:nowrap; }
.q-cifras span { display:block; font:700 10px/1.2 var(--etiqueta); letter-spacing:.1em; text-transform:uppercase; color:var(--muted); }
.q-fin .q-car { margin:0 0 12px; }
.q-fin .q-disco { box-shadow:0 0 0 1px var(--line-2), 0 0 0 4px #fff; }
.q-bots { display:flex; flex-wrap:wrap; gap:8px; }
.q-b { display:inline-flex; align-items:center; justify-content:center; gap:8px; min-height:44px; padding:0 18px; border:0; border-radius:0; background:var(--navy); color:#fff; box-shadow:inset 0 -3px 0 var(--ambar); font:400 16.5px/1 var(--titular); letter-spacing:.05em; text-transform:uppercase; text-decoration:none; }
.q-b:hover { background:#1d3d5c; }
.q-b.am { background:var(--ambar); color:var(--navy); box-shadow:inset 0 -3px 0 var(--navy); }
.q-b.am:hover { background:#ffc85a; }
.q-b svg { width:16px; height:16px; }
.q-copia { margin:10px 0 0; } .q-copia p { margin:0 0 4px; font:500 12.5px var(--largo); color:var(--muted); }
.q-copia textarea:focus-visible { outline:2px solid var(--navy); outline-offset:0; }
.q-copia textarea { width:100%; height:190px; padding:10px; border:1px solid var(--line-2); border-radius:0; font:400 14px/1.4 var(--texto); resize:none; color:var(--fg); background:#fff; }
.q-num { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1.15fr); gap:12px; }
.q-jug .q-nums { margin:0 0 14px; }
.q-cuatro { display:grid; grid-template-columns:1fr 1fr; gap:8px 6px; }
.q-cuatro b { display:block; font:400 38px/1.15 var(--titular); color:var(--navy); }
.q-cuatro span { display:block; font:700 10px/1.2 var(--etiqueta); letter-spacing:.1em; text-transform:uppercase; color:var(--muted); }
.q-barras { display:grid; gap:3px; }
.q-barra { display:grid; grid-template-columns:12px 1fr; gap:6px; align-items:center; font:700 11px/1 var(--etiqueta); color:var(--muted); }
.q-barra div { position:relative; height:14px; }
.q-barra i { position:absolute; inset:0 auto 0 0; min-width:20px; background:var(--no); transform-origin:left; animation:q-crece .6s ease-out .3s backwards; }
.q-barra.esta i { background:var(--ambar); }
.q-barra b { position:absolute; top:0; bottom:0; display:flex; align-items:center; justify-content:flex-end; padding:0 5px; color:#fff; font-weight:700; }
.q-barra.esta b { color:var(--navy); }
.q-barra b.cero { justify-content:flex-start; padding:0; color:var(--muted); }
@keyframes q-crece { from { transform:scaleX(0); } }
.q-sig { margin-top:10px; display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:8px 14px; }
.q-sig h2 { margin:0; }
.q-reloj { display:flex; align-items:center; gap:3px; font:400 27px/1 var(--titular); color:#fff; }
.q-reloj i { display:block; width:23px; height:34px; position:relative; perspective:120px; font-style:normal; }
.q-reloj i b { position:absolute; inset:0; display:grid; place-items:center; background:var(--navy); font-weight:400; }
.q-reloj i b::after { content:""; position:absolute; left:0; right:0; top:50%; border-top:1px solid rgba(255,255,255,.18); }
.q-reloj i.cae b { animation:q-cae .32s ease-in backwards; }
.q-reloj em { font-style:normal; color:var(--navy); padding:0 2px; }
@keyframes q-cae { from { transform:rotateX(88deg); } }

@media (max-width:1100px) { .q-grid { grid-template-columns:minmax(0,400px) minmax(0,1fr); } .q-cab,.q-fila { grid-template-columns:118px repeat(6,minmax(0,1fr)); gap:4px; } }
@media (max-width:899px) {
  .q-wrap { max-width:640px; padding-top:8px; }
  .q-top { gap:4px; margin-bottom:8px; padding-bottom:5px; }
  .q-top > div { width:100%; display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:10px; }
  .q-h { order:-1; margin:0; }
  .q-h .q-fecha { display:none; }
  .q-marca { font-size:19px; min-width:0; overflow:hidden; } .q-logo { width:23px; }
  h1 { font-size:34px; gap:9px; }
  .q-nav { width:100%; flex-wrap:nowrap; gap:2px; }
  .q-nav button { flex:1 1 auto; min-width:0; overflow:hidden; padding:0 6px; font-size:13px; letter-spacing:.05em; }
  .q-nav .q-comob { flex:0 0 40px; margin-left:0; padding:0; justify-content:center; }
  .q-comob span { position:absolute; width:1px; height:1px; overflow:hidden; clip-path:inset(50%); }
  .q-comob::before { content:"?"; font:400 22px var(--titular); }
  .q-comob i { display:none; }
  .q-como { grid-template-columns:repeat(3,minmax(0,1fr)); gap:0 8px; padding:8px 10px; margin-bottom:8px; }
  .q-como > div { gap:7px; }
  .q-como .cas { width:32px; height:32px; }
  .q-como .pal { padding:0; } .q-como .v { display:none; } .q-como .mk { position:static; } .q-como .mk svg { width:13px; height:13px; }
  .q-como p { font-size:12.5px; line-height:1.25; text-align:left; }
  .q-como .largo { display:none; }
  .q-grid { grid-template-columns:minmax(0,1fr); grid-template-areas:"izq" "jug"; gap:8px; }
  .q-izq { gap:8px; }
  .q-pzc { flex:none; }
  .q-pz, .acabada .q-pz { flex:none; height:160px; aspect-ratio:auto; }
  .q-pase { left:10px; top:24px; font-size:10.5px; letter-spacing:.1em; }
  .q-pista { margin-top:6px; padding-top:5px; font-size:12.5px; }
  .q-solo { display:inline; }
  .q-bus { margin-bottom:8px; }
  .q-cab, .q-fila { grid-template-columns:repeat(6,minmax(0,1fr)); gap:4px; }
  .q-cab span:first-child { display:none; }
  .q-cab { font-size:10px; letter-spacing:.05em; }
  .q-int { flex-direction:column-reverse; gap:8px; }
  .q-fila { grid-template-rows:auto 54px; row-gap:3px; }
  .q-quien { grid-column:1 / -1; min-height:26px; padding:3px 8px; }
  .q-fila.vacia { display:none; }
  .q-num { grid-template-columns:minmax(0,1fr) minmax(0,1.2fr); }
  body.q-escribe { padding-bottom:100vh; }
}
@media (max-width:430px) {
  .q-cifras.ley div:last-child b { font-size:23px; line-height:36px; }
  .q-cara { padding:12px 12px 14px; }
  .q-quienf .q-ec { position:absolute; width:1px; height:1px; overflow:hidden; clip-path:inset(50%); }   /* el club ya se ve en el escudo; en el móvil bajaba de línea */
  .q-bots .q-b { flex:1 1 140px; }
  .q-fin .q-par { flex-basis:calc(100% / var(--m,5)); }
}
@media (max-width:374px) { .q-nav button { padding:0 3px; font-size:12px; letter-spacing:.02em; white-space:normal; line-height:1.1; } .q-marca { font-size:17px; } h1 { font-size:31px; } .q-nav .q-comob { flex-basis:32px; } }
@media (prefers-reduced-motion:reduce) { *,*::before,*::after { animation:none !important; transition:none !important; } }
</style>

<div class="q-wrap">
  <header class="q-top">
    <div>
      <div class="q-marca"><a href="__PORTADA__" target="_top">__MARCA__<span>Al Segundo <b>Palo</b></span></a></div>
      <div class="q-h"><h1>¿Quién es?</h1><span class="q-fecha" id="fecha"></span></div>
    </div>
    <nav class="q-nav" aria-label="Partida">
      <button type="button" data-m="hoy" aria-pressed="true">El de hoy</button>
      <button type="button" data-m="P" aria-pressed="false">De Primera</button>
      <button type="button" data-m="L" aria-pressed="false">Leyendas</button>
      <button type="button" class="q-comob" id="comob" aria-expanded="false" aria-controls="como"><span>Cómo se juega</span><i></i></button>
    </nav>
  </header>

  <section class="q-como" id="como" aria-label="Cómo se juega" hidden></section>

  <main class="q-grid">
    <div class="q-izq" id="izq">
      <div class="q-pzc" id="pzc"><div class="q-pz" id="pz"></div><p class="q-pie" id="pie" hidden></p></div>
    </div>
    <div class="q-jug">
      <div class="q-fin" id="fin" hidden></div>
      <div class="q-nums" id="nums" hidden></div>
      <div class="q-bus" id="bus">
        <label for="q"><span id="quelabel">Escribe un jugador</span><span id="cuenta"></span></label>
        <input id="q" type="text" role="combobox" aria-expanded="false" aria-controls="lista" aria-autocomplete="list" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" enterkeyhint="go">
        <ul class="q-lista" id="lista" role="listbox" aria-label="Jugadores" hidden></ul>
      </div>
      <p class="q-ayuda" id="pista" hidden></p>
      <div class="q-cab" id="cab" aria-hidden="true"></div>
      <ol class="q-int" id="int" aria-label="Tus intentos"></ol>
    </div>
  </main>
  <div class="q-sr" role="status" aria-live="polite" id="voz"></div>
</div>

<script type="application/json" id="datos">__DATOS__</script>
<script>
(() => {
"use strict";
const E = JSON.parse(document.getElementById("datos").textContent);
const $ = s => document.querySelector(s);
const QUIETO = matchMedia("(prefers-reduced-motion: reduce)");
const MOVIL = matchMedia("(max-width: 899px)");
const esc = s => String(s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const num = n => n >= 1 && n <= 9 ? ["uno","dos","tres","cuatro","cinco","seis","siete","ocho","nueve"][n - 1] : String(n);
const MAX = 8;

/* ---------------------------------------------------------------- datos */
const L = {};
for (const k in E.ligas) {
  const l = E.ligas[k], por = {};
  l.j = l.j.map(a => ({ pid: a[0], n: a[1], s: a[2], pos: a[3], nac: a[4], fl: a[5], fn: a[6], cm: a[7], [k === "L" ? "clubes" : "gol"]: a[8], min: a[9] }));
  l.j.forEach(j => { por[j.pid] = j; j.q = llano(j.n); });
  L[k] = { T: l.equipos, j: l.j, por, F: l.fichas };
}
function llano(s) {
  return s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/ø/g, "o").replace(/ł/g, "l").replace(/đ|ð/g, "d")
    .replace(/ß/g, "ss").replace(/æ/g, "ae").replace(/ı/g, "i").replace(/[^a-z0-9 ]+/g, " ").trim();
}
const CAL = JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(E.cal), (c, i) => c.charCodeAt(0) ^ E.k.charCodeAt(i % E.k.length))));
const DIAS = Object.keys(CAL).sort();

/* ---------------------------------------------------------------- fecha (la de Madrid) */
const fmtM = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Madrid", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" });
function madrid() {
  const p = {}; fmtM.formatToParts(new Date()).forEach(x => p[x.type] = x.value);
  return { f: p.year + "-" + p.month + "-" + p.day, s: (+p.hour % 24) * 3600 + +p.minute * 60 + +p.second };
}
const MESES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(" ");
const larga = f => +f.slice(8) + " de " + MESES[+f.slice(5, 7) - 1];
const ayer = f => new Date(Date.parse(f + "T12:00:00Z") - 864e5).toISOString().slice(0, 10);
const claseDe = f => Math.round((Date.parse(f) - Date.parse(E.desde)) / 864e5) % 2 ? "L" : "P";   /* alternan */
const pidDe = f => { if (CAL[f]) return CAL[f]; const d = DIAS.filter(x => claseDe(x) === claseDe(f));
  return CAL[d[Math.abs(Math.round(Date.parse(f) / 1728e5)) % d.length]]; };
function edad(fn) {
  if (!fn) return null;
  const h = madrid().f;
  return +h.slice(0, 4) - +fn.slice(0, 4) - (h.slice(5) < fn.slice(5) ? 1 : 0);
}

/* ---------------------------------------------------------------- lo que se guarda */
const CLAVE = "quien-es/v2";
let G = { hoy: null, st: { j: 0, g: 0, r: 0, mr: 0, u: "", d: [0,0,0,0,0,0,0,0] }, visto: false };
try { const g = JSON.parse(localStorage.getItem(CLAVE)); if (g && g.st) G = g; } catch (e) {}
const guarda = () => { try { localStorage.setItem(CLAVE, JSON.stringify(G)); } catch (e) {} };

/* ---------------------------------------------------------------- comparar */
const LINEA = p => p === 0 ? 0 : p >= 1 && p <= 3 ? 1 : p >= 4 && p <= 8 ? 2 : p >= 9 ? 3 : -1;   /* 12: «Extremo» sin banda */
const NLINEA = ["portería", "defensa", "medio campo", "ataque"];
const CORTO = ["Portero", "Central", "Lateral<br>derecho", "Lateral<br>izquierdo", "Medio<br>defensivo", "Medio", "Media<br>punta", "Interior<br>derecho", "Interior<br>izquierdo", "Extremo<br>derecho", "Extremo<br>izquierdo", "Delantero", "Extremo"];
function comparar(liga, a, b) {                      /* a: el probado; b: el escondido */
  const l = L[liga], T = l.T, f = l.F[b.pid], r = [];
  const ley = liga === "L", eq = T[a.s], cid = ley ? a.s : eq[3], paso = f.paso.filter(x => x[0] === cid);
  if (ley) r.push(a.s === b.s ? { e: "ok", d: 0, t: "Su club más recordado es " + eq[2] + ", como el del escondido." }
    : paso.length ? { e: "casi", d: 0, t: "El escondido también pasó por " + eq[2] + "." } : { e: "no", d: 0, t: "El escondido no jugó en " + eq[2] + "." });
  else if (a.s === b.s) r.push({ e: "ok", d: 0, t: "Juega en " + eq[2] + ", como el escondido." });
  else if (paso.length) r.push({ e: "casi", d: 0, t: paso.every(x => x[1] === "can" || x[1] === "fil")
      ? "Pasó por la cantera o el filial de " + eq[2] + ", pero ya no está allí." : "Jugó en " + eq[2] + ", pero ya no está allí." });
  else r.push({ e: "no", d: 0, t: "No ha jugado en " + eq[2] + "." });
  r[0].v = eq[3] || "-"; r[0].et = eq[0]; r[0].sg = eq[4] || "";

  const P = E.puestos;
  if (a.pos < 0) r.push({ e: "no", d: 0, v: null, t: "No tenemos su puesto." });
  else if (a.pos === b.pos) r.push({ e: "ok", d: 0, v: a.pos, t: "Juegan en el mismo puesto: " + P[a.pos].toLowerCase() + "." });
  else if (LINEA(a.pos) === LINEA(b.pos)) r.push({ e: "casi", d: 0, v: a.pos, t: "Juega en la misma línea (" + NLINEA[LINEA(b.pos)] + "), pero en otro puesto." });
  else r.push({ e: "no", d: 0, v: a.pos, t: "No juega en esa línea." });

  const comun = a.nac.filter(p => b.nac.includes(p));
  const conts = new Set(b.nac.map(p => E.cont[p])), cerca = a.nac.map(p => E.cont[p]).find(c => c && conts.has(c));
  if (!a.nac.length) r.push({ e: "no", d: 0, v: null, t: "No tenemos su país." });
  else if (comun.length === a.nac.length && comun.length === b.nac.length) r.push({ e: "ok", d: 0, t: "La misma nacionalidad: " + lista(a.nac) + "." });
  else if (comun.length) r.push({ e: "casi", d: 0, t: "Comparten " + lista(comun) + ", pero no todas las nacionalidades." });
  else if (cerca) r.push({ e: "casi", d: 0, t: "No es de su país, pero sí de su continente: " + cerca + "." });
  else r.push({ e: "no", d: 0, t: "Ni ese país ni ese continente." });
  r[2].v = a.nac.length ? a.fl : null; r[2].et = a.nac.join(", "); r[2].mas = a.nac.length - 1;

  if (ley) r.push(cifra(+a.fn.slice(0, 4) || null, +b.fn.slice(0, 4) || null, 3, "Nació el mismo año.", "El escondido nació después", "El escondido nació antes", "año", "años"));
  else r.push(cifra(edad(a.fn), edad(b.fn), 2, "Tiene los mismos años.", "El escondido es mayor", "El escondido es más joven", "año", "años"));
  r.push(cifra(a.cm || null, b.cm || null, 3, "Mide lo mismo.", "El escondido es más alto", "El escondido es más bajo", "centímetro", "centímetros"));
  if (ley) r.push(cifra(a.clubes, b.clubes, 1, "Pasó por los mismos clubes de la Liga.", "El escondido pasó por más clubes de la Liga", "El escondido pasó por menos clubes de la Liga", "club", "clubes"));
  else r.push(cifra(a.gol, b.gol, 2, "Lleva los mismos goles en Liga.", "El escondido ha marcado más", "El escondido ha marcado menos", "gol", "goles"));
  return r;
}
function cifra(a, b, margen, igual, mas, menos, u, us) {
  if (a === null || b === null) return { e: "no", d: 0, v: null, t: "No tenemos ese dato." };
  const d = b - a;
  if (!d) return { e: "ok", d: 0, v: a, t: igual };
  const casi = Math.abs(d) <= margen;
  return { e: casi ? "casi" : "no", d: d > 0 ? 1 : -1, v: a,
    t: (d > 0 ? mas : menos) + (casi ? ", por " + (margen === 1 ? "un " + u : num(margen) + " " + us) + " como mucho." : ", por más de " + (margen === 1 ? "un " + u : num(margen) + " " + us) + ".") };
}
const lista = a => a.length > 1 ? a.slice(0, -1).join(", ") + " y " + a[a.length - 1] : a[0];

/* ---------------------------------------------------------------- las casillas */
const SVG = (d, ancho) => '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="' + d + '" fill="none" stroke="currentColor" stroke-width="' + (ancho || 2.2) + '" stroke-linecap="round" stroke-linejoin="round"/></svg>';
const MK = { ok: SVG("M1.5 6.5L4.5 9.5 10.5 2.5"), casi: SVG("M1.5 4.6q2.2-2 4.5 0t4.5 0M1.5 8.6q2.2-2 4.5 0t4.5 0", 1.7),
  "1": '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M6 1.5L11 10H1z" fill="currentColor"/></svg>',
  "-1": '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M6 10.5L1 2h10z" fill="currentColor"/></svg>' };
const COLS = { P: ["Equipo", "Puesto", "País", "Edad", "Altura", "Goles"], L: ["Club", "Puesto", "País", "Nació", "Altura", "Clubes"] };
const ESTADO = { ok: "igual", casi: "cerca", no: "no" };
function casilla(c, i, anim) {
  const COL = COLS[P.liga];
  let v;
  if (c.v === null || c.v === undefined) v = '<span class="v">–</span>';
  else if (i === 0) v = E.cr[c.v] ? '<span class="pl"><img alt="" src="' + E.cr[c.v] + '"></span>' : '<span class="t">' + esc(c.sg) + "</span>";
  else if (i === 1) v = '<span class="t">' + CORTO[c.v] + "</span>";
  else if (i === 2) v = (E.bd[c.v] ? '<img class="bn" alt="" src="' + E.bd[c.v] + '">' : '<span class="t">' + esc(c.et) + "</span>") + (c.mas > 0 ? '<span class="mas">+' + c.mas + "</span>" : "");
  else v = '<span class="v">' + (i === 4 ? (c.v / 100).toFixed(2).replace(".", ",") : c.v) + "</span>";
  const mk = (c.e === "ok" ? MK.ok : c.e === "casi" ? MK.casi : "") + (c.d ? MK[c.d] : "");
  const valor = c.v === null ? "sin dato" : i === 0 || i === 2 ? c.et : i === 1 ? E.puestos[c.v] : i === 4 ? c.v + " centímetros" : c.v;
  const frase = COL[i] + ": " + valor + ", " + ESTADO[c.e] + ". " + c.t;
  return '<button type="button" class="cas ' + c.e + (anim ? " anim" : "") + '" data-t="' + esc(c.t) + '" aria-label="' + esc(frase) + '">'
    + '<span class="pal"' + (anim ? ' style="animation-delay:' + (i * 140) + 'ms"' : "") + ">" + v + '<span class="mk">' + mk + "</span></span></button>";
}

/* ---------------------------------------------------------------- la partida */
let P = null;                                        /* {modo, liga, pid, i:[pids], fin:0|1|2, f} */
let ocupado = 0, timers = [];
const despues = (ms, fn) => { if (QUIETO.matches) ms = 0; timers.push(setTimeout(fn, ms)); };
const rondas = { P: null, L: null };
const escondido = () => L[P.liga].por[P.pid];

function deHoy() {
  const f = madrid().f;
  if (!G.hoy || G.hoy.f !== f) { G.hoy = { f, pid: pidDe(f), i: [], fin: 0 }; guarda(); }
  return Object.assign(G.hoy, { modo: "hoy", liga: claseDe(f) });
}
let vistos = [];
function nueva(liga) {
  const hoy = pidDe(madrid().f);
  let pool = Object.keys(L[liga].F).filter(p => p !== hoy && !vistos.includes(p));
  if (!pool.length) { vistos = []; pool = Object.keys(L[liga].F).filter(p => p !== hoy); }
  const pid = pool[Math.floor(Math.random() * pool.length)];
  vistos.push(pid);
  return { modo: liga, liga, pid, i: [], fin: 0 };
}

/* ---------------------------------------------------------------- la pizarra */
const NS = "http://www.w3.org/2000/svg";
/* los ocho puntos de la jugada: la anchura fija y la altura en partes de la pizarra */
const SITIOS = [[300,.87],[205,.76],[386,.74],[484,.57],[300,.57],[176,.66],[112,.50],[232,.42]];
let V = { H: 268, s: 1, serie: 0 };                  /* alto de la pizarra en unidades, escala y versión del dibujo */
const punto = k => [SITIOS[k][0], SITIOS[k][1] * V.H];
const banda = () => [66, .45 * V.H];
const figura = () => { const e = V.H > 560 ? 1.45 : V.H > 330 ? 1.22 : 1; return { x: 348, y: 40, e }; };
const llegada = () => { const f = figura(); return [f.x - 3 * f.e, f.y + 106 * f.e]; };
const PALO = [322, 21], FUERA = [196, 12];
function nodo(tag, at, padre) { const n = document.createElementNS(NS, tag); for (const k in at) n.setAttribute(k, at[k]); if (padre) padre.appendChild(n); return n; }
const f1 = p => p[0].toFixed(1) + " " + p[1].toFixed(1);
function curva(a, b, comba) {                        /* un pase: un arco suave */
  const dx = b[0] - a[0], dy = b[1] - a[1], d = Math.hypot(dx, dy) || 1;
  return "M" + f1(a) + "Q" + f1([(a[0] + b[0]) / 2 - dy / d * comba, (a[1] + b[1]) / 2 + dx / d * comba]) + " " + f1(b);
}
const recorta = (a, b, q) => { const d = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1; return [b[0] - (b[0] - a[0]) * q / d, b[1] - (b[1] - a[1]) * q / d]; };
function filtro(padre, x, y, w, h) {                 /* el grano de la tiza, del tamaño justo de lo que pinta */
  const id = "q-f" + (++V.serie), f = nodo("filter", { id, filterUnits: "userSpaceOnUse", x, y, width: w, height: h }, padre);
  nodo("feTurbulence", { type: "fractalNoise", baseFrequency: ".85", numOctaves: 2, seed: 4 }, f);
  nodo("feDisplacementMap", { in: "SourceGraphic", scale: 2.8 }, f);
  return "url(#" + id + ")";
}
function caja(pts, m) {
  const x = pts.map(p => p[0]), y = pts.map(p => p[1]);
  return [Math.min(...x) - m, Math.min(...y) - m, Math.max(...x) - Math.min(...x) + 2 * m, Math.max(...y) - Math.min(...y) + 2 * m];
}
/* Lo pintado queda quieto con su filtro; lo que se anima es una máscara blanca que lo va destapando. */
function trazado(padre, pts, margen, anim, mascara, atrs) {
  const g = nodo("g", atrs || {}, padre), b = caja(pts, margen), dentro = nodo("g", { filter: filtro(g, ...b) }, g);
  if (anim && !QUIETO.matches) {
    const id = "q-m" + (++V.serie), m = nodo("mask", { id, maskUnits: "userSpaceOnUse", x: b[0], y: b[1], width: b[2], height: b[3] }, g);
    let fin = 0;
    mascara.forEach(([d, ancho, ms, espera]) => {
      const p = nodo("path", { d, fill: "none", stroke: "#fff", "stroke-width": ancho, "stroke-linecap": "round", pathLength: 1 }, m);
      p.style.strokeDasharray = "1 2"; p.style.animation = "q-traza " + ms + "ms ease-out " + espera + "ms backwards";
      fin = Math.max(fin, ms + espera);
    });
    dentro.setAttribute("mask", "url(#" + id + ")");
  }
  return dentro;
}
function fondo(f) {
  const H = V.H, b = H - 5, linea = d => '<path d="' + d + '"/>';
  let red = "", marcas = "";
  for (let x = 268; x < 344; x += 11) red += "M" + x + " 10V34";
  for (let y = 18; y < 34; y += 8) red += "M258 " + y + "H342";
  SITIOS.forEach((_, k) => { const [x, y] = punto(k); marcas += '<path d="M' + (x - 5) + " " + (y - 5) + "l10 10M" + (x + 5) + " " + (y - 5) + 'l-10 10"/>'; });
  const fil = '<filter id="q-fondo" filterUnits="userSpaceOnUse" x="0" y="0" width="600" height="' + H + '"><feTurbulence type="fractalNoise" baseFrequency=".85" numOctaves="2" seed="4"/><feDisplacementMap in="SourceGraphic" scale="2.6"/></filter>';
  f.innerHTML = "<defs>" + fil + "</defs>"
    + '<g fill="none" stroke="#f4ecd9" stroke-width="3" stroke-linecap="round" filter="url(#q-fondo)">'
    + '<g opacity=".68">' + linea("M18 34H582") + linea("M18 34V" + H) + linea("M582 34V" + H) + linea("M18 " + b + "H582") + linea("M160 34V150H440V34")
    + linea("M232 34V80H368V34") + linea("M250 150Q300 182 350 150") + linea("M240 " + b + "C240 " + (b - 76) + " 360 " + (b - 76) + " 360 " + b)
    + linea("M18 48Q32 48 32 34") + linea("M582 48Q568 48 568 34") + '<circle cx="300" cy="112" r="2.5" fill="#f4ecd9"/></g>'
    + '<g opacity=".42" stroke-width="2.6">' + marcas + "</g>"
    + '<g opacity=".5" stroke-width="1.4"><path d="' + red + '"/></g>'
    + '<path d="M258 34V9H342V34" stroke-width="5"/></g>';
}
const SILUETA = { camiseta: "M27 27Q35 34 43 27L60 34L69 54L57 60L52 49L53 76L17 76L18 49L13 60L1 54L10 34Z",
  resto: "M17 76L53 76L57 97L40 99L35 85L30 99L13 97ZM21 99L18 119l-9 2M49 99L52 119l9 2" };
function hombre(svg, color, escudo) {                /* el que espera al segundo palo, de espaldas */
  const f = figura(), g = nodo("g", { transform: "translate(" + f.x + " " + f.y + ") scale(" + f.e + ")" }, svg);
  const c = nodo("g", { "class": "cami" }, g);
  nodo("path", { d: SILUETA.camiseta, fill: color }, c);
  const tz = nodo("g", { fill: "none", stroke: "#f4ecd9", "stroke-width": 3, "stroke-linecap": "round", "stroke-linejoin": "round", filter: filtro(g, -8, -6, 86, 134) }, g);
  nodo("circle", { cx: 35, cy: 13, r: 12 }, tz);
  nodo("path", { d: SILUETA.camiseta }, tz); nodo("path", { d: SILUETA.resto }, tz);
  const q = nodo("g", { "class": "incog", fill: "none", stroke: "#f0b23e", "stroke-width": 5, "stroke-linecap": "round", "stroke-linejoin": "round", filter: filtro(g, 16, 34, 40, 42) }, g);
  nodo("path", { d: "M27 46C27 37 44 37 44 46C44 53 35 52 35 61" }, q); nodo("path", { d: "M35 69h.1" }, q);
  const e = nodo("g", { "class": "cami" }, g);
  nodo("circle", { cx: 35, cy: 52, r: 14, fill: "#fff" }, e);
  nodo("image", { href: escudo, x: 24, y: 41, width: 22, height: 22 }, e);
}
function balon(x, y) {
  const el = $("#balon"), r = el.offsetWidth / 2;
  el.style.transform = "translate3d(" + (x * V.s - r).toFixed(1) + "px," + (y * V.s - r).toFixed(1) + "px,0)";
}
function lleva(path, ms, fin) {                      /* el balón recorre un trazo (los puntos se calculan antes) */
  const L_ = path.getTotalLength(), pts = [];
  for (let i = 0; i <= 40; i++) pts.push(path.getPointAtLength(L_ * i / 40));
  const en = k => { const a = Math.min(39, Math.floor(k * 40)), t = k * 40 - a; return [pts[a].x + (pts[a + 1].x - pts[a].x) * t, pts[a].y + (pts[a + 1].y - pts[a].y) * t]; };
  if (QUIETO.matches) { balon(pts[40].x, pts[40].y); return fin && fin(); }
  const yo = $("#pz").dataset.v; let t0 = 0;
  const c = now => {
    if ($("#pz").dataset.v !== yo) return;
    t0 = t0 || now; const k = Math.min(1, (now - t0) / ms);
    balon(...en(1 - Math.pow(1 - k, 1.8)));
    if (k < 1) requestAnimationFrame(c); else if (fin) fin();
  };
  requestAnimationFrame(c);
}
function dibujaPase(i, anim) {                       /* el pase del intento i (de 0) */
  const a = punto(i), b = punto(i + 1), ini = recorta(b, a, i ? 14 : 12), fin = recorta(a, b, 15), comba = i % 2 ? -18 : 18;
  const g = nodo("g", { "class": "tz-g" }, $("#pases")), d = curva(ini, fin, comba);
  const t = trazado(g, [ini, fin], 26, anim, [[d, 16, 450, 0]]);
  nodo("path", { "class": "tz", d, "stroke-width": 3.2 }, t);
  nodo("path", { "class": "tz", d: curva([ini[0], ini[1] + 2], [fin[0], fin[1] + 1.5], comba * 1.2), "stroke-width": 1.2, opacity: .5 }, t);
  const rec = nodo("g", anim ? { "class": "rec" } : {}, g);
  nodo("circle", { cx: b[0], cy: b[1], r: 11.5, fill: "#142c44" }, rec);
  nodo("circle", { "class": "tz", cx: b[0], cy: b[1], r: 11.5, "stroke-width": 2.6 }, rec);
  nodo("text", { x: b[0], y: b[1] + 4.6, "text-anchor": "middle" }, rec).textContent = i + 1;
  const guia = nodo("path", { d, fill: "none" }, g);
  return guia;
}
const GOL = [["M13 33h.1", 12], ["M12 52L9 98", 9], ["M94 30C72 10 40 22 39 57C38 92 74 98 92 82L93 62L72 63", 8], ["M130 54C110 54 106 92 126 93C146 94 152 55 130 54Z", 8],
  ["M168 14C166 42 160 74 165 88C169 96 178 91 183 85", 8], ["M210 18L204 68", 10], ["M202 91h.1", 12]];
function escribeGol(anim) {
  const x = 368, y = V.H * .61, e = V.H > 330 ? .95 : .9;
  const g = nodo("g", { transform: "translate(" + x + " " + y + ") scale(" + e + ")" }, $("#centro"));
  const t = trazado(g, [[0, 10], [225, 105]], 14, anim, GOL.map(([d], i) => [d, 18, 180, i * 100]));
  GOL.forEach(([d, w]) => nodo("path", { "class": "tz", d, "stroke-width": w, style: "stroke:#f0b23e" }, t));
}
function centro(anim) {                              /* el gol: la flecha sale de la banda, se abre y se cierra al segundo palo */
  const g = nodo("g", {}, $("#centro")), B = banda(), T = llegada(), hondo = .99 * V.H;
  const d = "M" + f1(B) + "C96 " + hondo.toFixed(1) + " 330 " + hondo.toFixed(1) + " " + f1(T);
  const pts = [B, T, [96, hondo * .9], [330, hondo * .9]];
  const t = trazado(g, pts, 26, anim, [[d, 20, 800, 0]]);
  nodo("path", { d, fill: "none", stroke: "#f0b23e", "stroke-width": 5.5, "stroke-linecap": "round", "stroke-dasharray": "12 10" }, t);
  const dx = T[0] - 330, dy = T[1] - hondo, m = Math.hypot(dx, dy), u = [dx / m, dy / m];
  const ala = a => [T[0] - 17 * (u[0] * Math.cos(a) - u[1] * Math.sin(a)), T[1] - 17 * (u[0] * Math.sin(a) + u[1] * Math.cos(a))];
  const punta = nodo("path", { "class": "tz", d: "M" + f1(ala(.62)) + "L" + f1(T) + "L" + f1(ala(-.62)), "stroke-width": 5.5, style: "stroke:#f0b23e", filter: filtro(g, ...caja([T, ala(.62), ala(-.62)], 8)) }, g);
  nodo("path", { "class": "tz", d: "M" + f1([B[0] - 24, B[1] - 9]) + "l18 18m0 -18l-18 18", "stroke-width": 3.4 }, g);
  const guia = nodo("path", { d, fill: "none" }, g), meta = nodo("path", { d: "M" + f1(T) + "L" + f1(PALO), fill: "none" }, g);
  if (!anim || QUIETO.matches) { $("#pz").classList.add("descubierto"); balon(...PALO); escribeGol(false); return; }
  punta.style.animation = "q-ve .15s .75s backwards";
  lleva(guia, 850, () => {
    $("#pz").classList.add("descubierto");
    timers.push(setTimeout(() => lleva(meta, 220, () => { $("#red").classList.add("mueve"); escribeGol(true); }), 260));
  });
}
function mide() {
  const pz = $("#pz"), w = pz.clientWidth || 358, h = pz.clientHeight || 160;
  V = { H: Math.round(600 * h / w), s: w / 600, serie: V.serie };
}
function pizarra(anim) {                             /* redibuja la jugada; con anim, solo se mueve lo último */
  const pz = $("#pz"); pz.dataset.v = String(+(pz.dataset.v || 0) + 1);
  mide();
  const vb = 'viewBox="0 0 600 ' + V.H + '"', f = L[P.liga].F[P.pid], x = escondido(), tam = Math.max(13, 22 * V.s);
  const clave = [V.H, pz.clientWidth, P.liga, P.pid].join();
  if (pz.dataset.k === clave) {                      /* el campo y la silueta no cambian: solo la jugada, para no repintarlos */
    $("#pases").textContent = ""; $("#centro").textContent = ""; $("#red").classList.remove("mueve");
  } else {
    pz.dataset.k = clave;
  pz.innerHTML = '<svg class="fondo" ' + vb + ' aria-hidden="true"></svg><svg class="hombre" ' + vb + ' aria-hidden="true"></svg>'
    + '<svg class="jugada" ' + vb + ' role="img" aria-label="La jugada: un pase por cada intento, y alguien que espera al segundo palo"><g class="red" id="red"></g><g id="pases"></g><g id="centro"></g></svg>'
    + '<div class="q-balon" id="balon" style="width:' + tam + "px;height:" + tam + 'px" aria-hidden="true"><svg viewBox="-10 -10 20 20"><circle r="9" fill="#fff" stroke="#0d1d2d" stroke-width="1.5"/>'
    + '<path d="M0 -4L3.8 -1.2 2.4 3.4H-2.4L-3.8 -1.2Z" fill="#12263a"/><path d="M0 -4V-8.6M3.8 -1.2L8 -2.6M2.4 3.4L5 7.2M-2.4 3.4L-5 7.2M-3.8 -1.2L-8 -2.6" stroke="#12263a" stroke-width="1.1" fill="none"/></svg></div>'
    + '<span class="q-pase" id="paselbl"></span>';
  fondo($(".q-pz .fondo"));
  hombre($(".q-pz .hombre"), f.k, E.cr[L[P.liga].T[x.s][3]] || "");
  }
  pz.classList.remove("fin", "descubierto");
  const n = P.i.length, fallos = P.fin === 1 ? n - 1 : n, hechos = Math.min(fallos, 7), nuevo = anim && P.fin !== 1 && n >= 1 && n <= 7;
  for (let k = 0; k < hechos - (nuevo ? 1 : 0); k++) dibujaPase(k, false);
  const espera = k => k ? recorta(punto(k - 1), punto(k), 16) : punto(0);
  balon(...espera(nuevo ? hechos - 1 : hechos));
  $("#paselbl").textContent = P.fin === 1 ? "Gol en " + (n === 1 ? "un pase" : num(n) + " pases") : P.fin === 2 ? "Sin más pases" : P.liga === "L" ? "Una leyenda espera al segundo palo" : "Alguien de Primera espera al segundo palo";
  const pie = $("#pie");
  pie.hidden = true; pie.classList.remove("entra"); $("#pzc").classList.remove("con-pie");
  const fuera = () => {
    const a = punto(7), ini = recorta(FUERA, a, 14), d = curva(ini, FUERA, -14);
    const g = nodo("g", { "class": "tz-g ultimo" }, $("#pases"));
    const t = trazado(g, [ini, FUERA], 30, anim, [[d, 16, 600, 0]]);
    nodo("path", { "class": "tz", d, "stroke-width": 3.2 }, t);
    nodo("path", { "class": "tz", d: "M" + (FUERA[0] - 30) + " 8l12 12m0 -12l-12 12", "stroke-width": 3 }, g);
    const fin = () => {
      balon(...FUERA); pz.classList.add("descubierto");
      pie.textContent = P.modo === "hoy" ? "El siguiente, mañana" : "Se fue fuera"; pie.hidden = false; $("#pzc").classList.add("con-pie");
      if (anim) pie.classList.add("entra");
    };
    if (anim) lleva(nodo("path", { d, fill: "none" }, g), 600, fin); else fin();
  };
  if (P.fin === 1) {
    pz.classList.add("fin");
    const a = punto(hechos), b = recorta(a, banda(), 8);
    const d = curva(a, b, -26), t = trazado(nodo("g", { "class": "tz-g" }, $("#pases")), [a, b, [a[0], a[1] - 30], [b[0], b[1] - 30]], 30, anim, [[d, 16, 380, 0]]);
    nodo("path", { "class": "tz", d, "stroke-width": 2.6 }, t);
    if (anim) lleva(nodo("path", { d, fill: "none" }, $("#centro")), 380, () => centro(true)); else centro(false);
  } else if (P.fin === 2) {
    pz.classList.add("fin");
    if (anim) dibujaPase(6, false);
    fuera();
  } else if (nuevo) {
    lleva(dibujaPase(n - 1, true), 450);
  }
}
let pendiente = 0;
new ResizeObserver(() => {                           /* si cambia la forma de la pizarra, se vuelve a dibujar quieta */
  clearTimeout(pendiente);
  pendiente = setTimeout(() => {
    const pz = $("#pz"); if (!P || ocupado || !pz.clientWidth) return;
    if (Math.abs(Math.round(600 * pz.clientHeight / pz.clientWidth) - V.H) > 2 || Math.abs(pz.clientWidth / 600 - V.s) > .004) pizarra(false);
  }, 120);
}).observe(document.getElementById("pz"));

/* ---------------------------------------------------------------- la carrera */
const anios = e => e[0] === e[1] ? String(e[0]) : e[5] === "hoy" || !e[1] ? e[0] + "–hoy" : e[0] + "–" + String(e[1]).slice(2);
function parada(e, vista, gira, retraso, i) {
  const hoy = e[5] === "hoy", tag = hoy ? "Ahora" : e[5] === "ces" ? "Cesión" : e[5] === "fil" ? "Filial" : "";
  const dentro = !vista ? "?" : E.cr[e[3]] ? '<img alt="" src="' + E.cr[e[3]] + '">' : "<em>" + esc(e[4]) + "</em>";
  return '<li class="q-par' + (vista ? " vista" : "") + (hoy ? " hoy" : "") + (gira ? " gira" : "") + '"><span class="q-an">' + anios(e) + "</span>"
    + '<span class="q-disco"' + (gira ? ' style="animation-delay:' + retraso + 'ms"' : "") + (vista ? "" : ' aria-hidden="true"') + ">" + dentro + "</span>"
    + '<span class="q-nom">' + (vista ? esc(e[2]) : "") + "</span>" + (vista ? "" : '<span class="q-sr">Club sin descubrir</span>')
    + '<span class="q-tag">' + (vista || hoy ? tag : "") + "</span></li>";
}
function apellido(n) {
  let w = n.replace(/\s*\(.*\)/, "").split(/\s+/);
  if (w.length > 1 && /^(j[uú]nior|jr\.?|ii|iii)$/i.test(w[w.length - 1])) w.pop();
  if (w.length === 1) return w[0];
  let i = w.length - 1;
  while (i > 1 && /^(de|del|der|den|van|von|da|das|do|dos|di|el|la|le|al)$/i.test(w[i - 1])) i--;
  return w.slice(i).join(" ");
}
const columnas = (n, tope) => n <= tope ? Math.max(n, 4) : Math.ceil(n / Math.ceil(n / tope));   // filas parejas: siete en el móvil, 4 y 3
function ayuda() {                                   /* la única ayuda: con dos intentos por delante y con uno */
  const quedan = MAX - P.i.length, el = $("#pista");
  el.hidden = !!P.fin || quedan > 2;
  if (el.hidden) return;
  const ap = apellido(escondido().n), letras = llano(ap).replace(/ /g, "").length, ini = "<b>" + esc(ap[0].toUpperCase()) + "</b>";
  el.innerHTML = quedan === 2 ? "Te quedan dos. Su apellido empieza por " + ini + "." : "El último. Empieza por " + ini + " y tiene <b>" + num(letras) + " letras</b>.";
}

/* ---------------------------------------------------------------- las filas */
function fila(k, anim) {
  const l = L[P.liga], a = l.por[P.i[k]], r = comparar(P.liga, a, escondido());
  return '<li class="q-fila"><div class="q-quien"><i>' + (k + 1) + "</i><span>" + esc(a.n) + "</span></div>" + r.map((c, i) => casilla(c, i, anim)).join("") + "</li>";
}
function filas() {
  let h = P.i.map((_, k) => fila(k, false)).join("");
  if (!P.fin) for (let k = P.i.length; k < MAX; k++) h += '<li class="q-fila vacia" aria-hidden="true"><div class="q-quien"><i>' + (k + 1) + "</i></div>" + '<span class="q-hueco"></span>'.repeat(6) + "</li>";
  $("#int").innerHTML = h;
  $("#cab").innerHTML = "<span>Jugador</span>" + COLS[P.liga].map(c => "<span>" + c + "</span>").join("");
  $("#cab").hidden = MOVIL.matches && !P.i.length;
}
function contador() {
  const ley = P.liga === "L", q = ley ? "Escribe una leyenda" : "Un jugador de Primera";
  $("#cuenta").textContent = "Intento " + Math.min(P.i.length + 1, MAX) + " de " + MAX;
  $("#quelabel").textContent = ley ? q : "Escribe un jugador de Primera";
  $("#q").placeholder = P.i.length ? "Prueba con otro" : "Nombre o apellido";
  $("#fecha").textContent = P.modo === "hoy" ? larga(P.f) + (ley ? " · hoy, leyenda" : " · hoy, de Primera") : ley ? "Leyendas" : "De Primera";
  document.querySelectorAll(".q-nav [data-m]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.m === P.modo)));
}

/* ---------------------------------------------------------------- probar */
function probar(pid) {
  if (P.fin || ocupado || P.i.includes(pid) || !L[P.liga].por[pid]) return false;
  if (P.modo === "hoy" && P.f !== madrid().f) { carga("hoy"); return false; }
  P.i.push(pid);
  if (pid === P.pid) P.fin = 1; else if (P.i.length >= MAX) P.fin = 2;
  if (P.fin && P.modo === "hoy") apunta();
  if (P.modo === "hoy") guarda();
  const k = P.i.length - 1, hueco = $("#int").children[k];
  const tmp = document.createElement("template"); tmp.innerHTML = fila(k, !QUIETO.matches);
  if (hueco) hueco.replaceWith(tmp.content.firstChild); else $("#int").appendChild(tmp.content.firstChild);
  $("#cab").hidden = false;
  const r = comparar(P.liga, L[P.liga].por[pid], escondido());
  $("#voz").textContent = "Intento " + (k + 1) + ": " + L[P.liga].por[pid].n + ". " + r.map((c, i) => COLS[P.liga][i] + " " + ESTADO[c.e] + (c.d ? (c.d > 0 ? ", es más" : ", es menos") : "")).join(". ") + "."
    + (P.fin === 1 ? " ¡Gol! Era " + escondido().n + "." : P.fin === 2 ? " Sin más intentos. Era " + escondido().n + "." : "");
  if (MOVIL.matches) { $("#q").blur(); $("#pz").scrollIntoView({ block: "start", behavior: QUIETO.matches ? "auto" : "smooth" }); }
  if (P.fin) {
    ocupado = 1; $("#cuenta").textContent = "";
    $("#q").disabled = true;
    ayuda();
    despues(700, () => { pizarra(!QUIETO.matches); });
    despues(P.fin === 1 ? 3300 : 2500, () => { ocupado = 0; final(!QUIETO.matches); });
  } else {
    contador();
    ocupado = 1;
    despues(420, () => { ocupado = 0; pizarra(!QUIETO.matches); ayuda(); });
  }
  return true;
}
function apunta() {
  const s = G.st, f = P.f;
  s.j++;
  if (P.fin === 1) { s.g++; s.d[P.i.length - 1]++; s.r = s.u === ayer(f) ? s.r + 1 : 1; s.u = f; s.mr = Math.max(s.mr, s.r); }
  else { s.r = 0; }
}

/* ---------------------------------------------------------------- el final */
const IC_COMP = '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 15V3M7.5 7L12 2.6 16.5 7M5 11v9h14v-9"/></svg>';
function final(anim) {
  const l = L[P.liga], x = escondido(), f = l.F[P.pid], eq = l.T[x.s], gano = P.fin === 1, ley = P.liga === "L";
  const res = gano ? "¡Gol! Acertado en " + P.i.length + " de " + MAX : "No entró. Era…";
  const alt = x.cm ? (x.cm / 100).toFixed(2).replace(".", ",") : "–";
  const enLiga = !f.de ? "–" : !f.a ? f.de + "–hoy" : f.a !== f.de ? f.de + "–" + f.a : String(f.de);
  const cif = ley ? [[x.fn.slice(0, 4) || "–", "Nació"], [alt, "Altura"], [x.clubes ?? "–", "Clubes de la Liga"], [enLiga, "En España"]]
    : [[edad(x.fn) ?? "–", "Edad"], [alt, "Altura"], [f.pj, "Partidos"], [x.gol, "Goles"], [f.nm ? f.nm.toFixed(1).replace(".", ",") : "–", "Nota"]];
  document.querySelectorAll(".q-fila.vacia").forEach(e => e.remove());
  $(".q-grid").classList.add("acabada");
  const bandera = E.bd[x.fl] ? '<img alt="" src="' + E.bd[x.fl] + '">' : "";
  const escudo = E.cr[eq[3]] ? '<img alt="" src="' + E.cr[eq[3]] + '">' : "";
  const otra = P.modo === "hoy" ? (ley ? "Más leyendas" : "Más de Primera") : ley ? "Otra leyenda" : "Otro de Primera";
  const cuando = P.modo === "hoy" ? larga(P.f) : ley ? "Leyendas" : "De Primera";
  $("#fin").innerHTML = '<div class="q-giro' + (anim ? " anim" : "") + '"><article class="q-cara" style="--club:#12263a" aria-label="El jugador escondido">'
    + '<div class="q-res' + (gano ? "" : " mal") + '"><span>' + res + "</span><span>" + cuando + "</span></div>"
    + '<div class="q-quienf">' + escudo + '<div><h3 tabindex="-1" id="nombre">' + esc(x.n) + "</h3><p>" + bandera + "<span>" + esc(lista(x.nac)) + "</span><span>·</span><span>" + esc(E.puestos[x.pos]) + "</span><span class='q-ec'>·</span><span class='q-ec'>" + esc(eq[0]) + "</span></p></div></div>"
    + '<div class="q-cifras' + (ley ? " ley" : "") + '" style="--n:' + cif.length + '">' + cif.map(c => "<div><b>" + c[0] + "</b><span>" + c[1] + "</span></div>").join("") + "</div>"
    + '<ol class="q-car" style="--c:' + columnas(f.fila.length, 7) + ';--m:' + columnas(f.fila.length, 5) + '" aria-label="Su carrera">' + f.fila.map(e => parada(e, true, false, 0)).join("") + "</ol>"
    + '<div class="q-bots">' + (ley ? "" : '<a class="q-b" target="_top" href="' + E.ficha + P.pid + '">Ver su ficha</a>')
    + '<button type="button" class="q-b am" id="comp">' + IC_COMP + "<span>Compartir</span></button>"
    + '<button type="button" class="q-b" id="otra" data-l="' + P.liga + '">' + otra + "</button>"
    + '</div><div class="q-copia" id="copia" hidden><p>Cópialo desde aquí:</p><textarea readonly aria-label="Texto para compartir"></textarea></div></article>'
    + '<div class="q-dorso" aria-hidden="true">?</div></div>';
  $("#fin").hidden = false; $("#bus").hidden = true; $("#pista").hidden = true;
  const nums = () => {                               /* los números, un momento después: la carta entra sin tirones */
    $("#nums").innerHTML = numeros(); $("#nums").hidden = false;
    if (MOVIL.matches) $("#fin").after($("#nums")); else $("#izq").appendChild($("#nums"));
    reloj(true);
  };
  if (anim) despues(350, nums); else nums();
  if (anim) despues(60, () => { if (MOVIL.matches) $("#fin").scrollIntoView({ block: "start", behavior: "smooth" }); });
}
function numeros() {
  const s = G.st, f = madrid().f, racha = s.u === f || s.u === ayer(f) ? s.r : 0, max = Math.max(1, ...s.d);
  const esta = P.modo === "hoy" && P.fin === 1 ? P.i.length - 1 : -1;
  return '<div class="q-num"><section class="q-bloque"><h2>Tus números</h2><div class="q-cuatro">'
    + [[s.j, "Jugados"], [s.g, "Acertados"], [racha, "Racha"], [s.mr, "Mejor racha"]].map(c => "<div><b>" + c[0] + "</b><span>" + c[1] + "</span></div>").join("")
    + '</div></section><section class="q-bloque"><h2>En qué intento</h2><div class="q-barras">'
    + s.d.map((v, i) => '<div class="q-barra' + (i === esta ? " esta" : "") + '"><span>' + (i + 1) + "</span><div>" + (v ? '<i style="width:' + (v / max * 100) + '%"></i><b style="left:0;width:max(20px,' + (v / max * 100) + '%)">' + v + "</b>" : '<b class="cero">0</b>') + "</div></div>").join("")
    + "</div></section></div>"
    + '<section class="q-bloque q-sig"><h2 id="sigh">El siguiente, en</h2><div class="q-reloj" id="reloj" role="timer" aria-labelledby="sigh"></div><button type="button" class="q-b am" id="nuevo" hidden>Jugar el de hoy</button></section>';
}
let tic = 0;
function reloj(primero) {
  clearTimeout(tic);
  const el = $("#reloj"); if (!el) return;
  const m = madrid(), listo = G.hoy && G.hoy.f !== m.f;
  $("#nuevo").hidden = !listo; el.hidden = !!listo; $("#sigh").textContent = listo ? "Ya hay otro escondido" : "El siguiente, en";
  if (!listo) {
    const q = 86400 - m.s, t = [q / 3600, q % 3600 / 60, q % 60].map(v => String(Math.floor(v)).padStart(2, "0")).join("");
    if (!el.firstChild || primero) el.innerHTML = [0,1,2,3,4,5].map(i => (i === 2 || i === 4 ? "<em>:</em>" : "") + "<i><b>" + t[i] + "</b></i>").join("");
    else el.querySelectorAll("i").forEach((c, i) => { const b = c.firstChild; if (b.textContent !== t[i]) { b.textContent = t[i]; c.classList.remove("cae"); void c.offsetWidth; c.classList.add("cae"); } });
    el.setAttribute("aria-label", Math.floor(q / 3600) + " horas y " + Math.floor(q % 3600 / 60) + " minutos");
  }
  tic = setTimeout(() => reloj(false), 1000);
}

/* ---------------------------------------------------------------- compartir */
function texto() {
  const ley = P.liga === "L";
  const cab = "¿Quién es? · " + (P.modo === "hoy" ? (ley ? "leyenda · " : "") + larga(P.f) : ley ? "leyendas" : "de Primera") + " · " + (P.fin === 1 ? P.i.length + " de " + MAX : "sin acertar");
  const Q = { ok: "\u{1F7E9}", casi: "\u{1F7E8}", no: "\u2B1B" };
  return cab + "\n" + P.i.map(p => comparar(P.liga, L[P.liga].por[p], escondido()).map(c => Q[c.e]).join("")).join("\n");
}
async function comparte() {
  const t = texto(), etq = $("#comp span");
  const dice = s => { etq.textContent = s; $("#voz").textContent = s; setTimeout(() => { if (etq.isConnected) etq.textContent = "Compartir"; }, 2500); };
  if (navigator.share) {
    try { await navigator.share({ text: t }); return; } catch (e) { if (e && e.name === "AbortError") return; }
  }
  try { await navigator.clipboard.writeText(t); dice("Copiado"); return; } catch (e) {}
  const c = $("#copia"), a = c.querySelector("textarea");
  c.hidden = false; a.value = t; a.style.height = (P.i.length + 1) * 22 + 24 + "px"; a.focus(); a.select();
}

/* ---------------------------------------------------------------- cargar una partida */
function carga(modo, otra) {
  timers.forEach(clearTimeout); timers = []; ocupado = 0; clearTimeout(tic);
  if (modo === "hoy") { P = deHoy(); }
  else { if (otra || !rondas[modo]) rondas[modo] = nueva(modo); P = rondas[modo]; }
  $("#fin").hidden = true; $("#fin").innerHTML = ""; $("#nums").hidden = true; $("#nums").innerHTML = ""; $("#bus").hidden = false;
  $("#q").disabled = false; $("#q").value = ""; cierra(); quitaTip();
  $(".q-grid").classList.remove("acabada");
  contador(); filas(); ayuda(); pizarra(false);
  if (P.fin) { $("#cuenta").textContent = ""; final(false); }
}

/* ---------------------------------------------------------------- buscador */
let marcado = 0, hallados = [];
function busca(t) {
  const q = llano(t); if (!q) return null;
  const tok = q.split(/\s+/), l = L[P.liga], out = [];
  let repetido = false;
  for (const j of l.j) {
    const w = j.q.split(/\s+/);
    let nota = 0;
    if (j.q.startsWith(q)) nota = 3;
    else if (tok.every(k => w.some(x => x.startsWith(k)))) nota = 2;
    else if (q.length > 2 && j.q.replace(/ /g, "").includes(q.replace(/ /g, ""))) nota = 1;
    if (!nota) continue;
    if (P.i.includes(j.pid)) { repetido = true; continue; }
    out.push([nota, j]);
  }
  out.sort((a, b) => b[0] - a[0] || b[1].min - a[1].min || a[1].n.localeCompare(b[1].n, "es"));
  return { l: out.slice(0, 30).map(x => x[1]), repetido };
}
function cierra() { $("#lista").hidden = true; $("#q").setAttribute("aria-expanded", "false"); $("#q").removeAttribute("aria-activedescendant"); hallados = []; }
function pinta() {
  const r = busca($("#q").value), ul = $("#lista");
  if (!r || P.fin) return cierra();
  hallados = r.l; marcado = 0;
  const T = L[P.liga].T, ley = P.liga === "L";
  ul.innerHTML = hallados.length ? hallados.map((j, i) => '<li role="option" id="op' + i + '" data-i="' + i + '" aria-selected="' + (!i) + '">' + (E.cr[T[j.s][3]] ? '<img alt="" src="' + E.cr[T[j.s][3]] + '">' : "<em>" + esc(T[j.s][4] || "") + "</em>") + "<b>" + esc(j.n) + "</b><span>" + esc(T[j.s][0]) + (ley ? " · " + j.fn.slice(0, 4) : "") + "</span></li>").join("")
    : '<li class="q-nada" role="option" aria-disabled="true" aria-selected="false">' + (r.repetido ? "A ese ya lo has probado." : ley ? "No está entre las leyendas." : "Nadie con ese nombre en Primera.") + "</li>";
  ul.hidden = false; ul.scrollTop = 0; $("#q").setAttribute("aria-expanded", "true");
  if (hallados.length) $("#q").setAttribute("aria-activedescendant", "op0"); else $("#q").removeAttribute("aria-activedescendant");
  alto();
}
function alto() {
  const vv = window.visualViewport, h = (vv ? vv.height + vv.offsetTop : innerHeight) - $("#q").getBoundingClientRect().bottom - 14;
  $("#lista").style.maxHeight = Math.max(140, Math.min(360, h)) + "px";
}
function marca(i) {
  if (!hallados.length) return;
  marcado = (i + hallados.length) % hallados.length;
  const ul = $("#lista");
  [...ul.children].forEach((li, k) => li.setAttribute("aria-selected", String(k === marcado)));
  const li = ul.children[marcado];
  if (li.offsetTop < ul.scrollTop) ul.scrollTop = li.offsetTop; else if (li.offsetTop + li.offsetHeight > ul.scrollTop + ul.clientHeight) ul.scrollTop = li.offsetTop + li.offsetHeight - ul.clientHeight;
  $("#q").setAttribute("aria-activedescendant", "op" + marcado);
}
function elige(i) { const j = hallados[i]; if (!j || ocupado) return; if (probar(j.pid)) { $("#q").value = ""; cierra(); if (!MOVIL.matches && !P.fin) $("#q").focus(); } }
$("#q").addEventListener("input", pinta);
$("#q").addEventListener("keydown", e => {
  if (e.key === "ArrowDown") { e.preventDefault(); if ($("#lista").hidden) pinta(); else marca(marcado + 1); }
  else if (e.key === "ArrowUp") { e.preventDefault(); marca(marcado - 1); }
  else if (e.key === "Enter") { e.preventDefault(); elige(marcado); }
  else if (e.key === "Escape") { e.preventDefault(); if ($("#lista").hidden) $("#q").value = ""; cierra(); }
});
$("#q").addEventListener("focus", () => {
  if (!MOVIL.matches) return;
  document.body.classList.add("q-escribe");
  setTimeout(() => { $("#bus").scrollIntoView({ block: "start", behavior: QUIETO.matches ? "auto" : "smooth" }); }, 120);
  setTimeout(() => { if (!$("#lista").hidden) alto(); }, 600);
});
$("#q").addEventListener("blur", () => setTimeout(() => { if (document.activeElement !== $("#q")) { cierra(); document.body.classList.remove("q-escribe"); } }, 150));
$("#lista").addEventListener("mousedown", e => e.preventDefault());
$("#lista").addEventListener("click", e => { const li = e.target.closest("li[data-i]"); if (li) elige(+li.dataset.i); });
if (window.visualViewport) visualViewport.addEventListener("resize", () => {   /* al abrirse el teclado */
  if (MOVIL.matches && document.activeElement === $("#q")) $("#bus").scrollIntoView({ block: "start" });
  if (!$("#lista").hidden) alto();
});

/* ---------------------------------------------------------------- las frases de las casillas */
let tip = null, tipDe = null;
function quitaTip() { if (tip) tip.remove(); tip = null; tipDe = null; }
function ponTip(el) {
  if (tipDe === el) return;
  quitaTip(); tipDe = el;
  tip = document.createElement("div"); tip.className = "q-tip"; tip.setAttribute("aria-hidden", "true"); tip.textContent = el.dataset.t; document.body.appendChild(tip);
  const r = el.getBoundingClientRect(), w = tip.offsetWidth, h = tip.offsetHeight;
  tip.style.left = Math.max(16, Math.min(document.documentElement.clientWidth - 16 - w, r.left + r.width / 2 - w / 2)) + "px";
  tip.style.top = (r.top - h - 8 > 4 ? r.top - h - 8 : r.bottom + 8) + "px";
}
document.addEventListener("click", e => {
  const c = e.target.closest(".cas[data-t]");
  if (c) ponTip(c); else quitaTip();
  if (e.target.closest("#comp")) comparte();
  const o = e.target.closest("#otra"); if (o) { carga(o.dataset.l, true); scrollTo({ top: 0, behavior: QUIETO.matches ? "auto" : "smooth" }); }
  if (e.target.closest("#nuevo")) { carga("hoy"); scrollTo(0, 0); }
});
document.addEventListener("pointerover", e => { if (e.pointerType !== "mouse") return; const c = e.target.closest(".cas[data-t]"); if (c) ponTip(c); else if (tip) quitaTip(); });
document.addEventListener("focusin", e => { const c = e.target.closest(".cas[data-t]"); if (c && c.matches(":focus-visible")) ponTip(c); });
document.addEventListener("focusout", quitaTip);
addEventListener("scroll", quitaTip, { passive: true });
document.addEventListener("keydown", e => { if (e.key === "Escape") quitaTip(); });

/* ---------------------------------------------------------------- cómo se juega y pestañas */
const ej = (cls, v, mk) => '<span class="cas ' + cls + '" aria-hidden="true"><span class="pal"><span class="v">' + v + '</span><span class="mk">' + mk + "</span></span></span>";
const paso = (cls, v, mk, largo, corto) => "<div>" + ej(cls, v, mk) + '<p><span class="largo">' + largo + '</span><span class="q-solo">' + corto + "</span></p></div>";
$("#como").innerHTML = paso("ok", "26", MK.ok, "Un escondido al día: uno de Primera y, al siguiente, una leyenda. Ocho intentos; en verde, lo que coincide.", "Igual que él")
  + paso("casi", "24", MK.casi + MK[1], "En ámbar, anda cerca. La flecha dice si el escondido tiene más o menos.", "Anda cerca")
  + paso("no", "31", MK[-1], "En gris, no. Cada fallo es un pase; con dos intentos por delante sale la inicial del apellido.", "No; mira la flecha");
function como(abierto) { $("#como").hidden = !abierto; $("#comob").setAttribute("aria-expanded", String(abierto)); }
$("#comob").addEventListener("click", () => como($("#como").hidden));
document.querySelectorAll(".q-nav [data-m]").forEach(b => b.addEventListener("click", () => { if (b.dataset.m !== P.modo) carga(b.dataset.m); }));
MOVIL.addEventListener("change", () => carga(P.modo));
document.addEventListener("visibilitychange", () => { if (!document.hidden && P.modo === "hoy" && !P.fin && P.f !== madrid().f) carga("hoy"); });

como(!G.visto);
if (!G.visto) { G.visto = true; guarda(); }
carga("hoy");

__PRUEBA__
})();
</script>
"""
