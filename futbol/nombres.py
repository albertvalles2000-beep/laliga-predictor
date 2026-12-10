"""Cómo se nombra a cada equipo en un texto: con artículo y por su nombre corto, como en la prensa
(«el Athletic», «la Real Sociedad», «el Celta»), y no con el nombre oficial a palo seco."""
from __future__ import annotations

CORTO = {
    "Athletic Club": "Athletic", "Atlético de Madrid": "Atlético", "Barcelona": "Barça", "Celta de Vigo": "Celta",
    "Rayo Vallecano": "Rayo", "Real Betis": "Betis", "Deportivo": "Dépor", "Sporting Gijón": "Sporting",
    "Real Oviedo": "Oviedo", "Real Sociedad B": "Sanse", "Real Madrid": "Madrid",
}
FEMENINO = {"Real Sociedad", "Real Sociedad B", "Cultural Leonesa", "Ponferradina", "Gimnástica", "UD Las Palmas"}
SIN_ARTICULO = {"Las Palmas", "Osasuna"}   # «Osasuna» suele ir sin artículo; «Las Palmas» ya lo lleva


def corto(t: str) -> str:
    return CORTO.get(t, t)


# Nombre con el que LaLiga presenta a cada club (no el legal entero): va en las cabeceras de equipo y de partido, las
# tarjetas de Equipos y el buscador (decidido el 10/12/2026). En tablas, listados y el móvil, el corto; en los textos,
# como se habla. Los que no están aquí se quedan como están (Celta B, Real Sociedad B…).
OFICIAL = {
    "Alavés": "Deportivo Alavés", "Barcelona": "FC Barcelona", "Celta de Vigo": "RC Celta", "Deportivo": "RC Deportivo",
    "Elche": "Elche CF", "Espanyol": "RCD Espanyol", "Getafe": "Getafe CF", "Levante": "Levante UD", "Málaga": "Málaga CF",
    "Osasuna": "CA Osasuna", "Racing": "Real Racing Club", "Sevilla": "Sevilla FC", "Valencia": "Valencia CF",
    "Villarreal": "Villarreal CF",
    "Albacete": "Albacete BP", "Almería": "UD Almería", "Andorra": "FC Andorra", "Burgos": "Burgos CF", "Cádiz": "Cádiz CF",
    "Castellón": "CD Castellón", "Ceuta": "AD Ceuta FC", "Córdoba": "Córdoba CF", "Eibar": "SD Eibar", "Eldense": "CD Eldense",
    "Girona": "Girona FC", "Granada": "Granada CF", "Las Palmas": "UD Las Palmas", "Leganés": "CD Leganés",
    "Mallorca": "RCD Mallorca", "Sabadell": "CE Sabadell", "Sporting Gijón": "Real Sporting", "Tenerife": "CD Tenerife",
    "Valladolid": "Real Valladolid",
}


def oficial(t: str) -> str:
    return OFICIAL.get(t, t)


def doble(t: str) -> str:
    """HTML con el nombre oficial (ordenador) y el corto (móvil): clases .nm-of y .nm-ct del tema (tema.CSS)."""
    import html
    of, ct = oficial(t), corto(t)
    if of == ct:
        return html.escape(of)
    return f"<span class='nm-of'>{html.escape(of)}</span><span class='nm-ct'>{html.escape(ct)}</span>"


def el(t: str, mayus: bool = False) -> str:
    """«el Athletic», «la Real Sociedad», «Osasuna»."""
    n = corto(t)
    if t in SIN_ARTICULO:
        return n
    a = "la" if t in FEMENINO else "el"
    return f"{a.capitalize() if mayus else a} {n}"


def del_(t: str) -> str:
    """«del Athletic», «de la Real Sociedad», «de Osasuna»."""
    n = corto(t)
    if t in SIN_ARTICULO:
        return f"de {n}"
    return f"de la {n}" if t in FEMENINO else f"del {n}"


def al(t: str) -> str:
    n = corto(t)
    if t in SIN_ARTICULO:
        return f"a {n}"
    return f"a la {n}" if t in FEMENINO else f"al {n}"
