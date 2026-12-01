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
