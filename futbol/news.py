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


def _espn() -> list[dict]:
    try:
        d = json.loads(_get("https://site.api.espn.com/apis/site/v2/sports/soccer/esp.1/news?limit=50") or "{}")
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
