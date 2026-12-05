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
SIGNALS = {
    "lesión": r"lesi[oó]n|lesionad|rotura|esguince|molestias|parte m[eé]dico|baja (?:para|de|por)|se pierde|injur|ruled out|sidelined",
    "sanción": r"sancionad|sanci[oó]n|suspendid|expulsi[oó]n|expulsad|ciclo de amarillas|suspension|banned|red card",
    "entrenador": r"destitu|cesad|nuevo entrenador|nuevo t[eé]cnico|banquillo|ultim[aá]tum|sacked|new (?:coach|manager)",
    "crisis": r"crisis|pol[eé]mica|bronca|pitada|conflicto|tensi[oó]n|malestar|turmoil|criticism",
    "regreso": r"vuelve|regresa|recupera|recuperad|alta m[eé]dica|disponible|returns|back in training",
    "rotaciones": r"rotaci|rotar|descanso|reserva|dosificar|rest(?:ed|ing)",
}


def _get(url: str) -> str | None:
    try:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=20)
        return r.content.decode("utf-8", errors="replace") if r.status_code == 200 else None
    except requests.RequestException:
        return None


def _rss(team: str, slug: str) -> list[dict]:
    x = _get(MARCA.format(slug=slug))
    out = []
    for it in re.findall(r"<item>(.*?)</item>", x or "", re.S):
        g = lambda tag: html.unescape(re.sub(r"<!\[CDATA\[|\]\]>|<[^>]+>", "", (re.search(
            rf"<{tag}>(.*?)</{tag}>", it, re.S) or [None, ""])[1])).strip()
        try:
            date = parsedate_to_datetime(g("pubDate")).astimezone(tz=None).replace(tzinfo=None)
        except (TypeError, ValueError):
            continue
        out.append({"team": team, "date": date.isoformat(timespec="minutes"), "title": g("title"),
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


def _items(xml: str) -> list[dict]:
    out = []
    for it in re.findall(r"<item>(.*?)</item>", xml or "", re.S):
        g = lambda tag: html.unescape(re.sub(r"<!\[CDATA\[|\]\]>|<[^>]+>", "", (re.search(
            rf"<{tag}[^>]*>(.*?)</{tag}>", it, re.S) or [None, ""])[1])).strip()
        try:
            date = parsedate_to_datetime(g("pubDate")).astimezone(tz=None).replace(tzinfo=None)
        except (TypeError, ValueError):
            continue
        cats = " | ".join(html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", c)).strip() for c in re.findall(r"<category[^>]*>(.*?)</category>", it, re.S))
        out.append({"date": date.isoformat(timespec="minutes"), "title": g("title"), "summary": g("description")[:300], "link": g("link"),
                    "cats": cats})
    return out


def _general(teams: list[str]) -> list[dict]:
    pats = {t: re.compile(r"(?<![\wÁÉÍÓÚáéíóúñÑ])(" + "|".join(re.escape(a) for a in NICK.get(t, [t])) + r")(?![\wÁÉÍÓÚáéíóúñÑ])")
            for t in teams}
    out = []
    for source, url in GENERAL:
        for x in _items(_get(url)):
            cats = x.pop("cats", "")
            for t, rx in pats.items():
                if rx.search(x["title"]) or rx.search(cats):      # el titular o las etiquetas de equipo del medio
                    out.append({**x, "team": t, "source": source})
    return out


MEDIOS = ("marca.com", "as.com", "mundodeportivo.com", "relevo.com", "espn.com", "sport.es")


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
        for o in (d if isinstance(d, list) else [d]):
            if isinstance(o, dict) and isinstance(o.get("articleBody"), str) and len(o["articleBody"]) > len(texto):
                texto = limpio(o["articleBody"])
    if len(texto) < 400:
        cuerpo = (re.search(r"<article[^>]*>(.*?)</article>", x, re.S) or [None, x])[1]
        cuerpo = re.sub(r"<(script|style|figure|aside|nav|footer|form)[^>]*>.*?</\1>", " ", cuerpo, flags=re.S)
        ps = [limpio(p_) for p_ in re.findall(r"<p[^>]*>(.*?)</p>", cuerpo, re.S)]
        texto = "\n".join(p_ for p_ in ps if len(p_) > 60)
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


def tag(text: str) -> list[str]:
    t = text.lower()
    return [k for k, rx in SIGNALS.items() if re.search(rx, t)]


def refresh(teams: list[str]) -> pd.DataFrame:
    """Descarga las noticias de los equipos dados y las acumula en data/news.json."""
    items = []
    for t in teams:
        if t in MARCA_SLUG:
            items += _rss(t, MARCA_SLUG[t])
    items += [i for i in _espn() if i["team"] in teams]
    items += _general(teams)
    old = load()
    df = pd.concat([old, pd.DataFrame(items)], ignore_index=True) if items else old
    if df.empty:
        return df
    df = df.drop_duplicates(["team", "title"]).sort_values("date", ascending=False)
    df["signals"] = [tag(f"{a} {b}") for a, b in zip(df.title, df.summary.fillna(""))]
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(df.to_json(orient="records", force_ascii=False, indent=0), encoding="utf-8")
    return df


def load() -> pd.DataFrame:
    try:
        return pd.DataFrame(json.loads(PATH.read_text(encoding="utf-8")))
    except (FileNotFoundError, json.JSONDecodeError, ValueError):
        return pd.DataFrame(columns=["team", "date", "title", "summary", "link", "source", "signals"])


def week(team: str, before: pd.Timestamp, days: int = 7, n: int = 6) -> pd.DataFrame:
    """Titulares del equipo en los `days` días previos (primero los que tienen señales)."""
    df = load()
    if df.empty:
        return df
    d = pd.to_datetime(df.date)
    sel = df[(df.team == team) & (d <= before) & (d >= before - pd.Timedelta(days=days))].copy()
    sel["n_sig"] = sel.signals.map(len)
    return sel.sort_values(["n_sig", "date"], ascending=False).head(n)


# ---------------------------------------------------------------------------
# Qué titulares se pueden enseñar junto a un partido
_OFF = re.compile(r"\b(PP|PSOE|Vox|Sumar|Podemos|elecciones|Gobierno|Congreso|Senado|Moncloa|Feij[oó]o|Pedro S[aá]nchez|ministr[oa]|"
                  r"pol[ií]tic[oa]|tribunales?|juicio|herencia|boda|novia|novio|divorcio)\b", re.I)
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


def relevant(items: list[dict], home: str, away: str, days: int = 7, all_teams: list[str] | None = None) -> list[dict]:
    """Titulares de los dos equipos que pueden enseñarse junto a su partido: de los últimos `days` días,
    sin temas ajenos al fútbol (política, tribunales, vida privada) y sin los que hablan de otro rival
    («... no estará frente al Atlético» en la previa contra el Espanyol: es de otro partido)."""
    now = pd.Timestamp.now()
    lim = (now - pd.Timedelta(days=days)).strftime("%Y-%m-%d")
    others = [t for t in (all_teams or list(MARCA_SLUG)) if t not in (home, away)]
    pats = [re.compile(_PREP + re.escape(a) + r"\b", re.I) for t in others for a in _aliases(t)]
    out = []
    for x in items:
        if x.get("team") not in (home, away) or not x.get("title") or not (lim <= x.get("date", "") <= now.strftime("%Y-%m-%dT%H:%M")):
            continue
        txt = x["title"]
        if _OFF.search(txt) or _OFF.search(x.get("summary") or ""):
            continue
        if any(p.search(txt) for p in pats):
            continue
        out.append(x)
    return out
