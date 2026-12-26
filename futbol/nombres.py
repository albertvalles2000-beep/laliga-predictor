"""Cómo se nombra a cada equipo en un texto: con artículo y por su nombre corto, como en la prensa
(«el Athletic», «la Real Sociedad», «el Celta»), y no con el nombre oficial a palo seco."""
from __future__ import annotations

CORTO = {
    "Athletic Club": "Athletic", "Atlético de Madrid": "Atlético", "Barcelona": "Barça", "Celta de Vigo": "Celta",
    "Rayo Vallecano": "Rayo", "Real Betis": "Betis", "Deportivo": "Dépor", "Sporting Gijón": "Sporting",
    "Real Oviedo": "Oviedo", "Real Sociedad B": "Sanse", "Real Madrid": "Madrid",
}
# la Real Sociedad B se nombra «el Sanse» (así lo escribe el club: «dirigirá al Sanse»), no va aquí
FEMENINO = {"Real Sociedad", "Cultural Leonesa", "Ponferradina", "Gimnástica", "UD Las Palmas"}
SIN_ARTICULO = {"Las Palmas", "Osasuna"}   # «Osasuna» suele ir sin artículo; «Las Palmas» ya lo lleva


def corto(t: str) -> str:
    return CORTO.get(t, t)


def un_nombre(ps):
    """Copia de la tabla de jugadores con un solo nombre por jugador (`player_id`) y equipo: ESPN llama de dos maneras al
    mismo según el partido («Javier Guerra» / «Javi Guerra») y, agrupando por nombre, sale dos veces y con las cifras
    partidas. Manda el nombre con más partidos (empate, el más largo). Sin id, solo se le quitan los espacios sobrantes."""
    import pandas as pd
    if ps is None:
        return ps
    out = ps.copy()
    if out.empty or not {"player", "player_id", "team"} <= set(out.columns):
        return out
    out["player"] = out.player.map(lambda v: v.strip() if isinstance(v, str) else v)
    con = out.player_id.notna() & out.player.notna() & out.team.notna()
    if not con.any():
        return out
    x = out[con]
    g = x.groupby(["team", "player_id", "player"])
    n = (g.match_id.nunique() if "match_id" in x.columns else g.size()).reset_index(name="n")
    n["largo"] = n.player.str.len()
    uno = (n.sort_values(["n", "largo", "player"], ascending=[False, False, True])
           .drop_duplicates(["team", "player_id"]).set_index(["team", "player_id"]).player)
    out.loc[con, "player"] = uno.reindex(pd.MultiIndex.from_frame(x[["team", "player_id"]])).to_numpy()
    from .correcciones import nombres_buenos          # 25/12/2026: erratas y nombres repetidos de la fuente
    bien = nombres_buenos()
    if bien:
        ids = out.player_id.map(lambda v: str(int(float(v))) if pd.notna(v) else "")
        out.loc[ids.isin(bien), "player"] = ids[ids.isin(bien)].map(bien)
    return out


_ALIAS: dict = {}


def alias() -> dict:
    """{(equipo, nombre): nombre único} de la liga activa, solo los que cambian: para lo que llega solo con el nombre (la
    narración de `pbp_shots`, las bajas). Se calcula una vez por proceso y liga; si no se puede leer, {}."""
    try:
        from . import config, db
        if config.LIGA not in _ALIAS:
            ps = db.query("SELECT match_id, team, player, player_id FROM player_stats")
            x = ps.assign(uno=un_nombre(ps).player).dropna(subset=["team", "player", "uno"])
            # dos fichas distintas con un mismo nombre: si no van a parar al mismo, ese nombre no se toca
            g = x.groupby(["team", "player"]).uno.agg(["first", "nunique"])
            _ALIAS[config.LIGA] = {(t, p): u for (t, p), u, k in zip(g.index, g["first"], g["nunique"]) if k == 1 and u != p}
        return _ALIAS[config.LIGA]
    except Exception:
        return {}


def unificados(team: str, xs) -> set:
    """Los mismos nombres de un equipo, cada uno con su nombre único."""
    al = alias()
    return {al.get((team, x), x) for x in xs}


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
    "Valladolid": "Real Valladolid", "Racing Ferrol": "Racing Club Ferrol",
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


# clubes de fuera (o de otras categorías) que se nombran en femenino: «cedido por la Roma», «antes jugó en la Juventus»
FEM_FUERA = {"Roma", "Juventus", "Fiorentina", "Lazio", "Sampdoria", "Atalanta", "Salernitana", "Cremonese", "Spezia",
             "Reggina", "Reggina 1914", "Ternana", "Reggiana", "Triestina", "Sambenedettese", "Cultural Leonesa", "Ponferradina",
             "Gimnástica", "Gimnástica Segoviana", "Arandina", "Balona", "Real Sociedad", "UD Logroñés", "Unión Deportiva Logroñés"}


def el_club(n: str) -> str:
    """Cualquier club, como se dice en un texto: «el Barça», «la Real Sociedad», «Las Palmas», «la Roma», «el Metz»."""
    n = str(n or "").strip()
    if n.startswith("de "):           # «de Metz» (del «FC de Metz» de Wikidata)
        n = n[3:]
    if not n:
        return n
    for t, c in CORTO.items():        # nombre de la casa (Barcelona -> el Barça) o su corto
        if n in (t, c):
            return el(t)
    if n in SIN_ARTICULO or n.split(" ")[0] in ("Las", "Los", "La", "El"):
        return n
    return ("la " if n in FEMENINO or n in FEM_FUERA else "el ") + n


def al(n: str) -> str:
    """«al Málaga», «a la Juventus», «a Osasuna»."""
    t = el_club(n)
    return "al " + t[3:] if t.startswith("el ") else "a " + t


def articulo(n: str) -> str:
    """Artículo de un club escrito de cualquier forma (de la casa, corto u oficial): «el», «la» o «» (Osasuna, Las Palmas)."""
    n = str(n or "").strip()
    if n in FEMENINO or n in FEM_FUERA:
        return "la"
    t = next((k for k in set(CORTO) | set(OFICIAL) if n in (k, CORTO.get(k), OFICIAL.get(k))), n)
    if t in SIN_ARTICULO or n.split(" ")[0] in ("Las", "Los", "La", "El"):
        return ""
    return "la" if t in FEMENINO or n in FEMENINO or n in FEM_FUERA else "el"


def con_art(n: str, prep: str = "") -> str:
    """El club tal como viene, con su artículo y la preposición contraída: con_art("Real Sociedad", "de") → «de la Real
    Sociedad»; con_art("Getafe", "a") → «al Getafe»; con_art("Las Palmas", "de") → «de Las Palmas»."""
    a = articulo(n)
    if prep in ("de", "a") and a == "el":
        return f"{'del' if prep == 'de' else 'al'} {n}"
    return " ".join(x for x in (prep, a, n) if x)


def al(t: str) -> str:
    n = corto(t)
    if t in SIN_ARTICULO:
        return f"a {n}"
    return f"a la {n}" if t in FEMENINO else f"al {n}"


# Clubes de fuera de España que llegan con el nombre en inglés (ESPN): en la web van como se dicen en español
# (10/12/2026: «Partizan Belgrade» en una página pública). Solo nombres que no se confunden con palabras corrientes.
EXTRANJEROS = {
    "Partizan Belgrade": "Partizán de Belgrado", "Red Star Belgrade": "Estrella Roja", "Crvena Zvezda": "Estrella Roja",
    "Bayern Munich": "Bayern de Múnich", "Inter Milan": "Inter de Milán", "Sporting CP": "Sporting de Portugal",
    "Olympique Marseille": "Olympique de Marsella", "Marseille": "Marsella", "Red Bull Salzburg": "Salzburgo",
    "Shakhtar Donetsk": "Shajtar Donetsk", "Dynamo Kyiv": "Dinamo de Kiev", "Dynamo Kiev": "Dinamo de Kiev",
    "Dinamo Zagreb": "Dinamo de Zagreb", "Slavia Prague": "Slavia de Praga", "Sparta Prague": "Sparta de Praga",
    "AEK Athens": "AEK de Atenas", "Legia Warsaw": "Legia de Varsovia", "Rapid Vienna": "Rapid de Viena",
    "Austria Vienna": "Austria de Viena", "FC Copenhagen": "Copenhague", "Club Brugge": "Brujas",
    "Union St.-Gilloise": "Union Saint-Gilloise", "Strasbourg": "Estrasburgo", "Fenerbahce": "Fenerbahçe",
    "Besiktas": "Beşiktaş", "Ferencvaros": "Ferencváros", "Malmo FF": "Malmö", "Bodo/Glimt": "Bodø/Glimt",
    "Omonia Nicosia": "Omonia de Nicosia", "Slovan Bratislava": "Slovan de Bratislava", "Lech Poznan": "Lech Poznań",
    "Viktoria Plzen": "Viktoria Plzeň", "Jagiellonia Bialystok": "Jagiellonia Białystok",
    "Rakow Czestochowa": "Raków Częstochowa", "Lausanne-Sport": "Lausana", "Basel": "Basilea", "Bologna": "Bolonia",
    "Napoli": "Nápoles", "Mainz": "Maguncia", "Freiburg": "Friburgo", "Cologne": "Colonia",
    "Maccabi Tel-Aviv": "Maccabi Tel Aviv", "Lillestrom": "Lillestrøm",
    # rivales de Copa de categorías inferiores que ESPN escribe sin tildes (11/12/2026)
    "Real Jaen CF": "Real Jaén", "CD Tarancon": "CD Tarancón", "CD Artistico Navalcarnero": "Artístico Navalcarnero",
}


def extranjero(t: str) -> str:
    return EXTRANJEROS.get(t, t)


def sin_cero(s: str) -> str:
    """Cifras de una frase como se dicen (regla de los textos, 12/12/2026): «6», no «6,0»; «1 tiro», no «1,0 tiros»; y
    «ningún empate», no «0 empates». Solo para frases: las tablas siguen con su decimal para que las columnas cuadren."""
    import re as _re
    s = _re.sub(r"(?<![\d,.])(\d+),0(?!\d)", r"\1", s)
    s = _re.sub(r"(?<![\d,.])1 (tiro|remate|córner|gol|partido)s\b", r"1 \1", s)
    for n, cero in (("victorias", "ninguna victoria"), ("derrotas", "ninguna derrota"), ("empates", "ningún empate")):
        s = _re.sub(rf"(?<![\d,.])0 {n}\b", cero, s)
    return s


_LETRA9 = {2: "dos", 3: "tres", 4: "cuatro", 5: "cinco", 6: "seis", 7: "siete", 8: "ocho", 9: "nueve"}
_FEM9 = ("victoria", "derrota", "vez", "veces", "jornada", "baja", "tarjeta", "ocasión", "ocasiones", "roja", "amarilla", "semana",
         "una", "falta", "parada", "asistencia")


def letra9(s: str) -> str:
    """Del uno al nueve, en letra, dentro de una frase (regla de los textos, 20/12/2026): «5 puntos» → «cinco puntos»,
    «1 derrota» → «una derrota». Deja en cifra los puestos («20.º»), los decimales («1,5»), los porcentajes, los signos
    («+3») y los números de diez en adelante. Solo para frases; en tablas, marcadores y casillas se sigue con la cifra."""
    import re as _re

    def f(m):
        n, sig = int(m.group(1)), m.group(2) or ""
        if n == 1:
            return ("una" if sig.lower().startswith(_FEM9) else "un") + (" " + sig if sig else "")
        return _LETRA9[n] + (" " + sig if sig else "")
    return _re.sub(r"(?<![\d,.+−\-/])([1-9])(?:\s+([^\W\d_]+))?(?![\d%]|[.,]\d|\.?º|ª|\s*%)", f, s)
