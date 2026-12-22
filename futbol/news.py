"""Noticias de la semana de cada equipo.

Fuentes (permiten el acceso automático): feeds RSS por equipo de Marca y noticias de LaLiga de
ESPN. Cada titular se etiqueta con señales (lesión, sanción, entrenador, crisis, regreso,
rotaciones). Las noticias se guardan en data/news.json día a día: así se acumula histórico para
medir más adelante si estas señales predicen algo. Mientras tanto se muestran en el panel y se
usan en el pre-partido para registrar bajas confirmadas.
"""
from __future__ import annotations

import html
import json
import re
from functools import lru_cache
from email.utils import parsedate_to_datetime

import pandas as pd
import requests

from . import config
from .teams import canonical

UA = "laliga-predictor/0.1 (proyecto personal de prediccion)"
PATH = config.DATA_DIR / "news.json"
MARCA = "https://e00-marca.uecdn.es/rss/futbol/{slug}.xml"
MARCA_SLUG = {
    "Real Madrid": "real-madrid", "Barcelona": "barcelona", "Atlético de Madrid": "atletico", "Valencia": "valencia",
    "Sevilla": "sevilla", "Real Sociedad": "real-sociedad", "Villarreal": "villarreal", "Athletic Club": "athletic",
    "Real Betis": "betis", "Celta de Vigo": "celta", "Espanyol": "espanyol", "Getafe": "getafe", "Osasuna": "osasuna",
    "Rayo Vallecano": "rayo", "Alavés": "alaves", "Levante": "levante", "Elche": "elche", "Mallorca": "mallorca",
    "Girona": "girona", "Málaga": "malaga", "Racing": "racing-santander", "Deportivo": "deportivo",
    "Las Palmas": "las-palmas", "Valladolid": "valladolid", "Leganés": "leganes", "Real Oviedo": "oviedo",
    "Cádiz": "cadiz", "Granada": "granada", "Almería": "almeria", "Sporting Gijón": "sporting",
}
# Las señales se leen SOLO en el titular y con palabras que lo digan sin dudas: mejor una noticia sin etiqueta que una
# con etiqueta falsa. (Antes se buscaban también en la entradilla y con raíces sueltas: «expulsión» en la crónica daba
# «sanción» a todo el partido, «vuelve a Montilivi» daba «regreso», «reservadas» daba «rotaciones».)
SIGNALS = {
    # «baja ante…» o «se pierde…» a secas no dicen si es lesión o sanción: sin etiqueta. «Baja» solo cuenta con plazo.
    "lesión": r"\blesi[oó]n(?:es)?\b|\blesionad[oa]s?\b|\bse lesiona\b|\brotura\b|\besguince\b|\bmolestias\b|\bparte m[eé]dico\b"
              r"|\bbaja hasta\b|\b(?:semanas|meses|d[ií]as) de baja\b|\bbaja (?:de|durante|por) (?:\w+ )?(?:semanas|meses|d[ií]as)\b"
              r"|\bquir[oó]fano\b|\boperad[oa]\b|\binjur(?:y|ed|ies)\b|\bhamstring\b|\bruled out\b|\bout until\b|\bsidelined\b",
    "sanción": r"\bsancionad[oa]s?\b|\bsanci[oó]n(?:es)?\b|\bciclo de (?:amarillas|amonestaciones)\b|\bquinta amarilla\b"
               r"|\bapercibid[oa]s?\b|\bsuspension\b|\bbanned\b|\b(?:match|game) ban\b",
    "entrenador": r"\bdestitu(?:ye|yen|id[oa]s?|ci[oó]n)\b|\bcesad[oa]\b|\bnuevo (?:entrenador|t[eé]cnico)\b|\bultim[aá]tum\b|\bfulmina a\b"
                  r"|\bsacked\b|\bnew (?:head )?(?:coach|manager)\b",
    "crisis": r"\bcrisis\b|\bpitada\b|\bmalestar\b|\bturmoil\b",
    # «vuelve a ganar», «vuelve a Montilivi» o «el equipo vuelve a los entrenamientos» no son el regreso de un jugador
    "regreso": r"\b(?:vuelven?|regresan?) (?:a (?:la|una) (?:lista|convocatoria)|al grupo|con el grupo|al once)\b|\breaparec\w+\b"
               r"|\balta m[eé]dica\b|\breciben? el alta\b|\brecuperan? a\b|\brecuperad[oa]s? (?:para|de)\b|\b(?:est[aá]n?|ya) de vuelta\b"
               r"|\bya est[aá]n? disponibles?\b|\breturns? (?:to training|from injury)\b|\bback in training\b",
    # «rota» solo cuenta con el sujeto delante y en mayúscula («El Barça rota», no «la racha rota»)
    "rotaciones": r"\brotaci(?:[oó]n|ones)\b|\brotar[aá]n?\b|(?-i:\b[A-ZÁÉÍÓÚ][\wáéíóúñç]+ rota\b)|\b(?:da|dar[aá]|dio) descanso\b"
                  r"|\bdescanso (?:a|para) (?-i:[A-ZÁÉÍÓÚ])|\bdosifica\w*\b|\brotat(?:e|es|ed|ion)\b",
}
_SIG_RX = {k: re.compile("(?i)" + rx) for k, rx in SIGNALS.items()}


# ---------------------------------------------------------------------------
# Qué es noticia de un equipo y qué no
# Páginas de servicio que llegan por los mismos canales y no son noticia del equipo ni del partido: directos, horarios y
# televisión, resúmenes automáticos del marcador, juegos y encuestas, clasificaciones, portadas, galerías y venta de entradas.
_NO_NOTICIA = re.compile(
    r"\ben directo\b|\ben vivo\b|\ben streaming\b|\bminuto a minuto\b|\bonline hoy\b"
    r"|\bd[oó]nde ver\b|\bc[oó]mo ver\b|\bTV, horario\b|\bhorario,? (?:y )?(?:TV|d[oó]nde|canal)\b|\ba qu[eé] hora (?:es|juega)\b|\bcanal de TV\b"
    r"|\bres[uú]men(?:es)?(?:,| y) (?:goles|resultado)\b|\bresume, goles\b|\b(?:goles|resultado|marcador)(?:,| y) res[uú]men\b"
    r"|\bresultado, marcador y goles\b|\ban[aá]lisis y reacciones\b|\bgame highlights\b"
    r"|\bbiwenger\b|\bsuperpica\b|\bfantasy\b|\bcomunio\b"
    r"|\bas[ií] (?:est[aá]|queda|va) (?:la clasificaci[oó]n|la tabla|el cuadro|el sorteo)\b"
    r"|^portada de\b|\ben im[aá]genes\b|\blas (?:mejores )?im[aá]genes\b|\bcompra tus entradas\b", re.I)
# Otras secciones del club (no el primer equipo masculino)
_OTRA = re.compile(r"\bf[uú]tbol sala\b|\bfutsal\b|\bbalonmano\b|\bbaloncesto\b|\bbasket\b|\bhockey\b|\bfemenin[oa]s?\b|\bfemen[ií]\b"
                   r"|\bLiga F\b|\bCopa de la Reina\b|\bjuvenil(?:es)?\b|\bcadetes?\b", re.I)
# El equipo femenino contado sin la palabra (11/12/2026: «La Real reacciona a tiempo… en Abegondo», de Liga F, salía en la
# ficha de la Real Sociedad): se mira también la entradilla, pero solo con señales claras del equipo femenino
_ELLAS = re.compile(r"\bCopa de la Reina\b|\bequipo femenino\b|\bsecci[oó]n femenina\b|\bf[uú]tbol femenino\b|\bLiga F\b|\bjugadoras\b"
                    r"|\blas (?:locales|visitantes|futbolistas)\b", re.I)
# Filiales con nombre propio: un titular del filial no es noticia del primer equipo (el «… B» se resuelve en `_rx_equipo`)
_FILIAL = {"Real Madrid": r"\bCastilla\b(?! y Le[oó]n|[- ]La Mancha)", "Barcelona": r"\bBar[çc]a Atl[eè]tic\b|\bBarcelona Atl[eè]tic\b",
           "Atlético de Madrid": r"\bAtl[eé]tico Madrile[ñn]o\b|\bAtleti B\b", "Athletic Club": r"\bBilbao Athletic\b",
           "Real Sociedad": r"\bReal Sociedad (?:B|II)\b|\bSanse\b", "Celta de Vigo": r"\bCelta (?:de Vigo )?(?:B|II)\b|\bCelta Fortuna\b|\bFortuna\b",
           "Sevilla": r"\bSevilla Atl[eé]tico\b", "Real Betis": r"\bBetis Deportivo\b", "Deportivo": r"\bFabril\b",
           "Valencia": r"\bValencia (?:Mestalla|Basket)\b", "Osasuna": r"\bOsasuna Promesas\b", "Las Palmas": r"\bLas Palmas Atl[eé]tico\b",
           "Sporting Gijón": r"\bSporting Atl[eé]tico\b", "Málaga": r"\bAtl[eé]tico Malague[ñn]o\b"}
# Otros clubes que comparten nombre con uno de los nuestros
_HOMONIMO = {"Deportivo": r"\bDeportivo Alav[eé]s\b|\b(?:Club|Betis|Centro|Director) Deportivo\b|\bDeportivo (?!de\b)[A-ZÁÉÍÓÚ]\w+",
             "Racing": r"\bRacing (?:Club )?(?:de )?(?:Ferrol|Avellaneda|Estrasburgo|Montevideo)\b|\bRacing Club\b",
             "Sporting Gijón": r"\bSporting (?:CP|Clube|de Portugal|de Lisboa|de Braga|Braga)\b",
             "Atlético de Madrid": r"\bAtl[eé]tico (?!de\b|Madrid\b)[A-ZÁÉÍÓÚ]\w+", "Real Sociedad": r"\b[Ll]a Real (?:Federaci[oó]n|Academia)\b"}
# Cómo nombra un titular a cada equipo (los que no están aquí, por su nombre). «el Madrid», «la Real» solo con artículo.
NOMBRES = {"Barcelona": ["Barcelona", "Barça", "Barca"], "Atlético de Madrid": ["Atlético de Madrid", "Atlético", "Atletico", "Atleti"],
           "Real Madrid": ["Real Madrid", "el Madrid", "El Madrid", "al Madrid", "del Madrid", "un Madrid", "Un Madrid"], "Athletic Club": ["Athletic"],
           "Real Sociedad": ["Real Sociedad", "la Real", "La Real"], "Real Betis": ["Betis"], "Celta de Vigo": ["Celta"], "Rayo Vallecano": ["Rayo"],
           "Deportivo": ["Deportivo", "Dépor", "Depor"], "Racing": ["Racing"], "Sporting Gijón": ["Sporting"], "Real Oviedo": ["Oviedo"],
           "Las Palmas": ["Las Palmas"], "Celta B": ["Celta B", "Celta de Vigo B", "Celta Fortuna", "Fortuna"],
           "Real Sociedad B": ["Real Sociedad B", "Sanse"], "Valladolid": ["Valladolid", "Pucela"]}
_L = "A-Za-zÁÉÍÓÚÜÑÇáéíóúüñçàèòï"
_RX_EQ: dict = {}


def limpia(title: str) -> str:
    """Titular sin la coletilla de sección que añaden algunos medios («… | LaLiga EA Sports de fútbol: Primera divisió»,
    que además llega cortada)."""
    t = re.sub(r"\s+", " ", title or "").strip()
    return re.sub(r"\s*\|\s*(?:Sigue el partido|La ?Liga|Primera|Segunda|Copa del Rey|Champions|Europa League|Conference)\b[^|]*$", "", t).strip()


def _rx_equipo(team: str):
    if team not in _RX_EQ:
        al = sorted(NOMBRES.get(team, [team]), key=len, reverse=True)
        # ni «en Ceuta» (el sitio, no el club) ni el filial o la sección de otro deporte («Villarreal B», «Valencia Basket»)
        cola = "" if team.endswith(" B") else r"(?! (?:B|II|Atl[eè]tic|Femen\w*|Promesas|Basket)\b)"
        _RX_EQ[team] = re.compile(rf"(?<![{_L}\d])(?<!\b[Ee]n )(?:" + "|".join(re.escape(a) for a in al) + rf")(?![{_L}\d]){cola}")
    return _RX_EQ[team]


@lru_cache(maxsize=200_000)
def nombra(team: str, title: str) -> bool:
    """¿El titular nombra a este equipo (y no a su filial ni a otro club con el mismo nombre)?"""
    t = title or ""
    for d in (_FILIAL, _HOMONIMO):
        if team in d:
            t = re.sub(d[team], " ·· ", t)
    return bool(_rx_equipo(team).search(t))


# Marca tiene un canal propio de cada equipo: su asignación vale. En los canales generales (AS, Mundo Deportivo, Relevo y
# las noticias de liga de ESPN) el equipo sale de las etiquetas del medio y falla: cuelga del rival la rueda de prensa del
# otro entrenador y de equipos sin relación las piezas de toda la jornada. Ahí solo vale el titular.
PROPIAS = ("Marca",)


def _ellas(sm: str) -> bool:
    return bool(_ELLAS.search(sm)) and not re.search(r"\bprimer equipo\b", sm, re.I)


_EN = {"the", "of", "and", "to", "in", "over", "with", "after", "his", "their", "is", "are", "win", "wins", "need", "needs", "for",
       "from", "against", "stunner", "beat", "beats", "draw", "late", "goal", "how", "why", "what", "it", "be", "has", "have"}
_ES = {"el", "la", "los", "las", "de", "del", "que", "y", "con", "por", "para", "un", "una", "se", "su", "al", "en", "es", "lo"}


def es_ingles(t: str) -> bool:
    """Titular en inglés (14/12/2026: la Portada enseñaba titulares de ESPN en inglés). La web va en español."""
    w = re.findall(r"[a-záéíóúñü']+", (t or "").lower())
    en = sum(1 for x in w if x in _EN or x.endswith("'s"))
    return en >= 2 and en > sum(1 for x in w if x in _ES)


_RX_SECCION: list = []


def _otra_seccion(sm: str) -> bool:
    """¿La entradilla dice que es de otra sección del club? («el Barça de fútbol sala», «el conjunto de balonmano»).
    Que solo nombre otro deporte («el pabellón de baloncesto») no basta."""
    if not _RX_SECCION:
        al = {a for t in set(MARCA_SLUG) | set(NOMBRES) for a in (*NOMBRES.get(t, [t]), *_aliases(t))}
        quien = "|".join(re.escape(a) for a in sorted(al, key=len, reverse=True))
        _RX_SECCION.append(re.compile(rf"(?<![{_L}\d])(?:{quien}|(?i:equipo|conjunto|secci[oó]n))\s+(?i:de\s+(?:f[uú]tbol[\s-]+sala|"
                                      r"baloncesto|balonmano|hockey\s+(?:patines|hierba)|voleibol))\b"))
    # sin etiquetas (también la que queda a medias al recortar la entradilla) y con entidades y &nbsp; resueltos
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*(?:>|$)", "", sm or "")))
    return bool(_RX_SECCION[0].search(t))


def mostrable(x: dict) -> bool:
    """¿Se puede enseñar esta noticia como noticia de su equipo? Fuera las páginas de servicio, las otras secciones y
    filiales, y, en los canales generales, las que no nombran al equipo en el titular."""
    t, team = limpia(x.get("title") or ""), x.get("team") or ""
    if not t or es_ingles(t) or _NO_NOTICIA.search(t) or _OTRA.search(t) or _ellas(limpia(x.get("summary") or "")) \
            or _otra_seccion(x.get("summary") or ""):
        return False
    if x.get("source") in PROPIAS:      # del canal del equipo solo se quita lo que habla de su filial
        return not (team in _FILIAL and re.search(_FILIAL[team], t) and not nombra(team, t))
    # 20/12/2026: si el equipo solo sale como rival («… baja ante el Real Madrid», del Dépor), el titular es del otro, no suyo
    return nombra(team, t) and nombra(team, _sin_rival(team, t))


def _sin_rival(team: str, t: str) -> str:
    """El titular sin las menciones del equipo como rival («ante el Madrid», «contra el Dépor»)."""
    al = sorted(set(NOMBRES.get(team, [team])) | set(_aliases(team)), key=len, reverse=True)
    al = [re.sub(r"^(?:el|El|al|del|un|Un|la|La) ", "", a) for a in al]
    return re.sub(_PREP + r"(?:" + "|".join(re.escape(a) for a in al) + r")(?![A-Za-zÁÉÍÓÚÜÑáéíóúüñ])", " ·· ", t, flags=re.I)


def _get(url: str) -> str | None:
    try:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=20)
        return r.content.decode("utf-8", errors="replace") if r.status_code == 200 else None
    except requests.RequestException:
        return None


def _texto(s: str) -> str:
    """Texto de una etiqueta RSS: sin CDATA ni marcas, también cuando el canal los manda escapados
    (Diario de Navarra manda «&lt;![CDATA[…]]&gt;» y se colaba en los titulares)."""
    quita = lambda t: re.sub(r"<!\[CDATA\[|\]\]>|<[^>]+>", "", t)
    return quita(html.unescape(quita(s or ""))).strip()


def _rss(team: str, slug: str) -> list[dict]:
    x = _get(MARCA.format(slug=slug))
    out = []
    for it in re.findall(r"<item>(.*?)</item>", x or "", re.S):
        g = lambda tag: _texto((re.search(rf"<{tag}>(.*?)</{tag}>", it, re.S) or [None, ""])[1])
        try:
            date = parsedate_to_datetime(g("pubDate")).astimezone(tz=None).replace(tzinfo=None)
        except (TypeError, ValueError):
            continue
        out.append({"team": team, "date": date.isoformat(timespec="minutes"), "title": limpia(g("title")),
                    "summary": g("description")[:300], "link": g("link"), "source": "Marca"})
    return out


# Canales generales (no por equipo): cada noticia se asigna a los equipos que nombra el titular
# AS: los canales as.com/rss/futbol/*.xml dejaron de actualizarse en 2022; los vivos son los de feeds.as.com.
# Sport (sport.es) rechaza a los clientes que no son un navegador (406): no se lee, porque no falseamos el navegador.
GENERAL = [("AS", "https://feeds.as.com/mrss-s/pages/as/site/as.com/section/futbol/subsection/primera/"),
           ("AS", "https://feeds.as.com/mrss-s/pages/as/site/as.com/section/futbol/subsection/segunda/"),
           ("Mundo Deportivo", "https://www.mundodeportivo.com/rss/futbol"),
           ("Mundo Deportivo", "https://www.mundodeportivo.com/rss/futbol/laliga"), ("Relevo", "https://www.relevo.com/rss/")]
NICK = {"Barcelona": ["Barcelona", "Barça", "Barca"], "Atlético de Madrid": ["Atlético de Madrid", "Atlético", "Atleti"],
        "Real Madrid": ["Real Madrid"], "Athletic Club": ["Athletic"], "Real Sociedad": ["Real Sociedad"],
        "Real Betis": ["Betis"], "Celta de Vigo": ["Celta"], "Rayo Vallecano": ["Rayo"], "Deportivo": ["Deportivo", "Dépor"],
        "Racing": ["Racing"], "Sporting Gijón": ["Sporting"], "Real Oviedo": ["Oviedo"], "Las Palmas": ["Las Palmas"]}


# Prensa local (14/12/2026: «hay mil periódicos deportivos en España»). Canales que responden a nuestro User-Agent;
# los de Prensa Ibérica (Superdeporte, Faro de Vigo, LNE, Sport…) dan 406 y El Desmarque 403: no se leen.
# Por equipo: todo lo del canal es del equipo (se guarda; en los paneles solo sale si el titular lo nombra).
LOCAL = {
    "Athletic Club": [("El Correo", "https://www.elcorreo.com/rss/2.0/?section=/athletic"),
                      ("Mundo Deportivo", "https://www.mundodeportivo.com/rss/futbol/athletic-bilbao")],
    "Alavés": [("El Correo", "https://www.elcorreo.com/rss/2.0/?section=/alaves"),
               ("Mundo Deportivo", "https://www.mundodeportivo.com/rss/futbol/alaves")],
    "Real Sociedad": [("Diario Vasco", "https://www.diariovasco.com/rss/2.0/?section=/real-sociedad"),
                      ("Mundo Deportivo", "https://www.mundodeportivo.com/rss/futbol/real-sociedad")],
    "Sporting Gijón": [("El Comercio", "https://www.elcomercio.es/rss/2.0/?section=/sporting")],
    "Real Oviedo": [("El Comercio", "https://www.elcomercio.es/rss/2.0/?section=/real-oviedo")],
    "Granada": [("Ideal", "https://www.ideal.es/rss/2.0/?section=/granadacf"),
                ("Granada Hoy", "https://www.granadahoy.com/rss/granadacf/")],
    "Málaga": [("Diario Sur", "https://www.diariosur.es/rss/2.0/?section=/malagacf"),
               ("Málaga Hoy", "https://www.malagahoy.es/rss/malaga_cf/")],
    "Las Palmas": [("Canarias7", "https://www.canarias7.es/rss/2.0/?section=/deportes/ud-las-palmas")],
    "Racing": [("El Diario Montañés", "https://www.eldiariomontanes.es/rss/2.0/?section=/deportes/racing")],
    "Valencia": [("Las Provincias", "https://www.lasprovincias.es/rss/2.0/?section=/valenciacf"),
                 ("Mundo Deportivo", "https://www.mundodeportivo.com/rss/futbol/valencia")],
    "Sevilla": [("Diario de Sevilla", "https://www.diariodesevilla.es/rss/sevillafc/")],
    "Real Betis": [("Diario de Sevilla", "https://www.diariodesevilla.es/rss/realbetis/")],
    "Cádiz": [("Diario de Cádiz", "https://www.diariodecadiz.es/rss/cadizcf/")],
    "Espanyol": [("Mundo Deportivo", "https://www.mundodeportivo.com/rss/futbol/rcd-espanyol")],
    "Barcelona": [("Mundo Deportivo", "https://www.mundodeportivo.com/rss/futbol/fc-barcelona")],
}
# Generales de una ciudad o región: solo para sus equipos y solo lo que el titular nombra.
LOCAL_GENERAL = [
    ("Diario de Almería", "https://www.diariodealmeria.es/rss/deportes/", ["Almería"]),
    ("Estadio Deportivo", "https://www.estadiodeportivo.com/sitemaps/rss.xml", ["Sevilla", "Real Betis"]),
    ("Diario de Navarra", "https://www.diariodenavarra.es/rss/deportes.xml", ["Osasuna"]),
    ("El Faro de Ceuta", "https://elfarodeceuta.es/feed/", ["Ceuta"]),
    ("El Norte de Castilla", "https://www.elnortedecastilla.es/rss/2.0/?section=/deportes", ["Valladolid"]),
]


def _local(teams: list[str]) -> list[dict]:
    out = []
    for t in teams:
        for source, url in LOCAL.get(t, []):
            for x in _items(_get(url)):
                x.pop("cats", None)
                out.append({**x, "team": t, "source": source})
    for source, url, suyos in LOCAL_GENERAL:
        suyos = [t for t in suyos if t in teams]
        if not suyos:
            continue
        for x in _items(_get(url)):
            x.pop("cats", None)
            out += [{**x, "team": t, "source": source} for t in suyos if nombra(t, x["title"])]
    return out


def _items(xml: str) -> list[dict]:
    out = []
    for it in re.findall(r"<item>(.*?)</item>", xml or "", re.S):
        g = lambda tag: _texto((re.search(rf"<{tag}[^>]*>(.*?)</{tag}>", it, re.S) or [None, ""])[1])
        try:
            date = parsedate_to_datetime(g("pubDate")).astimezone(tz=None).replace(tzinfo=None)
        except (TypeError, ValueError):
            continue
        cats = " | ".join(html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", c)).strip() for c in re.findall(r"<category[^>]*>(.*?)</category>", it, re.S))
        out.append({"date": date.isoformat(timespec="minutes"), "title": limpia(g("title")), "summary": g("description")[:300], "link": g("link"),
                    "cats": cats})
    return out


def _general(teams: list[str]) -> list[dict]:
    """Noticias de los canales generales. Se guardan las que nombran al equipo en el titular y también las que el medio
    etiqueta con el equipo (sirven de archivo para las crónicas y las convocatorias), pero en los paneles solo se enseñan
    las primeras: lo decide `mostrable`."""
    pats = {t: re.compile(r"(?<![\wÁÉÍÓÚáéíóúñÑ])(" + "|".join(re.escape(a) for a in NICK.get(t, [t])) + r")(?![\wÁÉÍÓÚáéíóúñÑ])")
            for t in teams}
    out = []
    for source, url in GENERAL:
        for x in _items(_get(url)):
            cats = x.pop("cats", "")
            for t, rx in pats.items():
                if nombra(t, x["title"]) or rx.search(cats):      # el titular o las etiquetas de equipo del medio
                    out.append({**x, "team": t, "source": source})
    return out


MEDIOS = ("marca.com", "as.com", "mundodeportivo.com", "relevo.com", "espn.com", "sport.es",
          # prensa local (14/12/2026)
          "elcorreo.com", "diariovasco.com", "elcomercio.es", "ideal.es", "granadahoy.com", "diariosur.es", "malagahoy.es",
          "canarias7.es", "eldiariomontanes.es", "lasprovincias.es", "diariodesevilla.es", "diariodecadiz.es",
          "diariodealmeria.es", "estadiodeportivo.com", "diariodenavarra.es", "elfarodeceuta.es", "elnortedecastilla.es")


def articulo(url: str, max_chars: int = 7000) -> dict:
    """Texto de un artículo público de prensa (para leerlo entero y sacar ideas con palabras propias; nunca se copia).
    Solo medios de la lista, con nuestro User-Agent de siempre. {"titulo", "texto", "url"} o {"error"}."""
    from urllib.parse import urlparse
    host = (urlparse(url).hostname or "").lower()
    if not any(host == m or host.endswith("." + m) for m in MEDIOS):
        return {"error": f"medio fuera de la lista ({host})", "url": url}
    try:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=25)
    except requests.RequestException as ex:
        return {"error": str(ex)[:120], "url": url}
    if r.status_code != 200:
        return {"error": f"el medio responde {r.status_code} (no se insiste ni se falsea el navegador)", "url": url}
    x = r.content.decode(r.encoding or "utf-8", errors="replace") if (r.encoding or "").lower() not in ("utf-8", "") else r.content.decode("utf-8", errors="replace")
    limpio = lambda t: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()
    tit = limpio((re.search(r"<h1[^>]*>(.*?)</h1>", x, re.S) or [None, ""])[1])
    texto = ""
    for blob in re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', x, re.S):
        try:
            d = json.loads(blob)
        except ValueError:
            continue
        pila = d if isinstance(d, list) else [d]
        while pila:                      # también dentro de «@graph» (Diario de Sevilla y otros del grupo Joly)
            o = pila.pop()
            if isinstance(o, list):
                pila += o
            elif isinstance(o, dict):
                if isinstance(o.get("articleBody"), str) and len(o["articleBody"]) > len(texto):
                    texto = limpio(o["articleBody"])
                pila += [v for v in o.values() if isinstance(v, (list, dict))]
    if len(texto) < 400:
        for cuerpo in ((re.search(r"<article[^>]*>(.*?)</article>", x, re.S) or [None, x])[1], x):   # si el <article> se queda corto, la página
            cuerpo = re.sub(r"<(script|style|figure|aside|nav|footer|form)[^>]*>.*?</\1>", " ", cuerpo, flags=re.S)
            ps = [limpio(p_) for p_ in re.findall(r"<p[^>]*>(.*?)</p>", cuerpo, re.S)]
            t_ = "\n".join(p_ for p_ in ps if len(p_) > 60)
            if len(t_) > len(texto):
                texto = t_
            if len(texto) >= 400:
                break
    if len(texto) < 200:
        return {"error": "no se pudo sacar el texto (página de directo, vídeo o muro de pago)", "url": url, "titulo": tit}
    return {"titulo": tit, "texto": texto[:max_chars], "url": url}


def _espn() -> list[dict]:
    try:
        d = json.loads(_get(f"{config.ESPN_BASE}/news?limit=50") or "{}")
    except json.JSONDecodeError:
        return []
    out = []
    for a in d.get("articles", []):
        teams = [canonical(c.get("description", "")) for c in a.get("categories", []) if c.get("type") == "team"]
        for t in set(teams):
            out.append({"team": t, "date": pd.Timestamp(a.get("published")).tz_convert(None).isoformat(timespec="minutes"),
                        "title": a.get("headline", ""), "summary": (a.get("description") or "")[:300],
                        "link": (a.get("links", {}).get("web", {}) or {}).get("href", ""), "source": "ESPN"})
    return out


def tag(title: str) -> list[str]:
    """Señales que el TITULAR sostiene por sí solo (no se mira la entradilla)."""
    return list(_tag(limpia(title)))


# 13/12/2026: la salud de un presidente o un directivo no es la baja de un jugador («Florentino Pérez, operado con éxito del
# tendón de Aquiles» salía como «lesión» y encabezaba el partido de la jornada)
_NO_JUGADOR = re.compile(r"(?i)\bpresident[ea]\b|\bFlorentino\b|\bLaporta\b|\bCerezo\b|\bdirector deportivo\b|\bconsejer[oa]\b|\bdirectiv[oa]\b")


@lru_cache(maxsize=50_000)
def _tag(t: str) -> tuple:
    out = tuple(k for k, rx in _SIG_RX.items() if rx.search(t))
    if _NO_JUGADOR.search(t):
        out = tuple(k for k in out if k not in ("lesión", "regreso"))
    return out


def refresh(teams: list[str]) -> pd.DataFrame:
    """Descarga las noticias de los equipos dados y las acumula en data/news.json."""
    items = []
    for t in teams:
        if t in MARCA_SLUG:
            items += _rss(t, MARCA_SLUG[t])
    items += [i for i in _espn() if i["team"] in teams]
    items += _general(teams)
    items += _local(teams)
    old = load()
    df = pd.concat([old, pd.DataFrame(items)], ignore_index=True) if items else old
    if df.empty:
        return df
    df["title"] = df.title.fillna("").map(limpia)
    df = df.drop_duplicates(["team", "title"]).sort_values("date", ascending=False)
    # la prensa local trae mucho (cientos de titulares por equipo): se guardan sus dos últimos meses
    locales = {src for v in LOCAL.values() for src, _ in v} | {src for src, _, _ in LOCAL_GENERAL}
    viejo = pd.to_datetime(df.date, errors="coerce") < pd.Timestamp.now() - pd.Timedelta(days=60)
    df = df[~(df.source.isin(locales - {"Marca", "AS", "Mundo Deportivo", "Relevo"}) & viejo)]
    df["signals"] = [tag(a) for a in df.title]
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(df.to_json(orient="records", force_ascii=False, indent=0), encoding="utf-8")
    return df


def load() -> pd.DataFrame:
    try:
        return pd.DataFrame(json.loads(PATH.read_text(encoding="utf-8")))
    except (FileNotFoundError, json.JSONDecodeError, ValueError):
        return pd.DataFrame(columns=["team", "date", "title", "summary", "link", "source", "signals"])


def week(team: str, before: pd.Timestamp, days: int = 7, n: int = 6) -> pd.DataFrame:
    """Titulares del equipo en los `days` días previos (primero los que tienen señales). Solo noticias del equipo
    (`mostrable`), sin temas ajenos al fútbol, con el titular limpio y las señales que el titular sostiene."""
    df = load()
    if df.empty:
        return df
    d = pd.to_datetime(df.date)
    sel = df[(df.team == team) & (d <= before) & (d >= before - pd.Timedelta(days=days))].copy()
    if sel.empty:
        return sel
    ok = [mostrable(x) and not _OFF.search(x.get("title") or "") and not _OFF.search(x.get("summary") or "") for x in sel.to_dict("records")]
    sel = sel[pd.Series(ok, index=sel.index)]
    sel["title"] = sel.title.map(limpia)
    sel["signals"] = sel.title.map(tag)
    sel = sel.sort_values("date", ascending=False).drop_duplicates("title")
    sel["n_sig"] = sel.signals.map(len)
    return sel.sort_values(["n_sig", "date"], ascending=False).head(n)


# ---------------------------------------------------------------------------
# Qué titulares se pueden enseñar junto a un partido
_OFF = re.compile(r"\b(PP|PSOE|Vox|Sumar|Podemos|elecciones|Gobierno|Congreso|Senado|Moncloa|Feij[oó]o|Pedro S[aá]nchez|ministr[oa]|"
                  r"pol[ií]tic[oa]|tribunales?|juicio|herencia|boda|novia|novio|divorcio)\b", re.I)
# Junto a un partido de liga, un titular de otra competición es de otro partido (salvo que traiga una baja o un regreso)
_OTRA_COMP = re.compile(r"\bCopa\b|\bChampions\b|\bEuropa League\b|\bConference\b|\bSupercopa\b|\bMundial\b|\bselecci[oó]n\b")
_PREP = r"(?:frente al?|ante el|ante la|ante|contra el|contra la|contra|en el campo del|visita al?|visita a la)\s+"


def _aliases(team: str) -> list[str]:
    words = [w for w in team.split() if w not in ("Real", "Club", "de", "CF", "CD", "UD", "SD", "RC", "FC")]
    out = {team}
    if words and len(words[0]) > 3:
        out.add(words[0])
    if team == "Real Madrid":
        out.add("Madrid")
    if team == "Barcelona":
        out.add("Barça")
    return sorted(out, key=len, reverse=True)


_CAL: dict = {}


def _calendario() -> list[tuple]:
    """(inicio, local, visitante, jugado) de la temporada en curso, leído de la base en modo solo lectura."""
    if "c" not in _CAL:
        rows = []
        try:
            import sqlite3
            con = sqlite3.connect(f"file:{config.DB_PATH}?mode=ro", uri=True)
            try:
                for d, h, loc, vis, pl in con.execute("SELECT date, time, home, away, played FROM matches WHERE season = (SELECT MAX(season) FROM matches)"):
                    rows.append((pd.Timestamp(f"{d} {h}" if h else f"{d} 23:59"), loc, vis, bool(pl)))
            finally:
                con.close()
        except Exception:
            rows = []
        _CAL["c"] = rows
    return _CAL["c"]


def _ventana(home: str, away: str, days: int, when, now: pd.Timestamp) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    """Entre qué fechas una noticia es «de la semana de ese partido». De un equipo (home == away) o de un partido que no
    está en el calendario, los últimos `days` días. De un partido ya empezado, los `days` días anteriores al inicio (lo
    de después es de otro partido). De uno por jugar, los últimos `days` días si es el próximo de alguno de los dos; si
    antes tienen otro, todavía no hay prensa de ese partido (None)."""
    cal = _calendario() if home != away else []
    if when is None:
        when = next((d for d, h, a, _ in cal if h == home and a == away), None)
    if when is None or home == away:
        return now - pd.Timedelta(days=days), now
    when = pd.Timestamp(when)
    if when <= now:
        return when - pd.Timedelta(days=days), when
    hoy = now.normalize()
    if cal:      # este partido tiene que ser el siguiente de al menos uno de los dos
        sig = [min((d for d, h, a, pl in cal if not pl and d >= hoy and t in (h, a)), default=when) for t in (home, away)]
        if all(d < when for d in sig):
            return None
    elif when - now > pd.Timedelta(days=days + 3):
        return None
    return now - pd.Timedelta(days=days), now


def hasta(home: str, away: str, when=None) -> pd.Timestamp:
    """Hasta cuándo cuentan las noticias «de la semana» de un partido: su inicio si ya empezó; si no, ahora.
    Para `week(equipo, hasta(local, visitante))` en la ficha de un partido."""
    now = pd.Timestamp.now()
    v = _ventana(home, away, 7, when, now)
    return v[1] if v else now


def relevant(items: list[dict], home: str, away: str, days: int = 7, all_teams: list[str] | None = None, when=None) -> list[dict]:
    """Titulares de los dos equipos que pueden enseñarse junto a su partido: noticias del equipo (`mostrable`), de la
    semana de ese partido (`_ventana`; `when` es su inicio y, si no se da, se busca en el calendario), sin temas ajenos
    al fútbol (política, tribunales, vida privada) y sin los que hablan de otro rival («... no estará frente al
    Atlético» o «Respeto excesivo entre Sabadell y Eibar» junto al partido contra el Castellón: son de otro partido).
    Con home == away son las noticias de la semana de ese equipo. Devuelve copias con el titular limpio y sus señales."""
    now = pd.Timestamp.now()
    v = _ventana(home, away, days, when, now)
    if v is None:
        return []
    ini, fin = v[0].strftime("%Y-%m-%d"), v[1].strftime("%Y-%m-%dT%H:%M")
    partido = home != away
    others = [t for t in (all_teams or list(MARCA_SLUG)) if t not in (home, away)]
    pats = [re.compile(_PREP + re.escape(a) + r"\b", re.I) for t in others for a in _aliases(t)]
    out = []
    for x in items:
        if x.get("team") not in (home, away) or not x.get("title") or not (ini <= x.get("date", "") <= fin):
            continue
        if not mostrable(x):
            continue
        txt = limpia(x["title"])
        if _OFF.search(txt) or _OFF.search(x.get("summary") or ""):
            continue
        if any(p.search(txt) for p in pats) or (partido and any(nombra(t, txt) for t in others)):
            continue
        sig = tag(txt)
        if partido and _OTRA_COMP.search(txt) and not {"lesión", "sanción", "regreso"} & set(sig):
            continue
        out.append({**x, "title": txt, "signals": sig})
    return out
