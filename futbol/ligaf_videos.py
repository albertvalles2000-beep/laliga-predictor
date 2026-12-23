"""Resúmenes en vídeo de Liga F: el canal oficial de Liga F en YouTube («Liga F», UCvd-mSKHgcji8-N9asTFA2w).

Se lee la lista de subidas del canal con la API de datos de YouTube (`videos._subidas`: la clave la añade el proxy del
entorno, aquí no se lee ni se guarda) y se quedan los vídeos titulados «LOCAL n - m VISITANTE | RESUMEN Liga F …».
Cada uno se casa con su partido por el marcador, la fecha (se publica en los cuatro días siguientes) y el nombre de los
dos equipos. Lo guardado (data/ligaf/videos.json) no se borra y en cada pasada solo se leen las subidas nuevas.
Si un partido no tiene su vídeo, no se pone nada.
"""
from __future__ import annotations

import json
import re
import unicodedata

import pandas as pd

from . import config

CANAL = ("UCvd-mSKHgcji8-N9asTFA2w", "Liga F")
PATH = config.ROOT / "data" / "ligaf" / "videos.json"
TITULO = re.compile(r"^\s*(.+?)\s+(\d+)\s*-\s*(\d+)\s+(.+?)\s*\|\s*RESUMEN", re.I)
# cómo sale cada equipo en los títulos del canal (con patrocinador: «Costa Adeje Tenerife», «Deportivo ABANCA»…)
ALIAS = {"Alavés": ("ALAVES",), "Athletic Club": ("ATHLETIC",), "Atlético Madrid": ("ATLETICO",), "Barcelona": ("BARCELONA",),
         "Deportivo": ("ABANCA", "RC DEPORTIVO", "DEPOR "), "Dux Logroño": ("LOGRONO",), "Eibar": ("EIBAR",),
         "Espanyol": ("ESPANYOL", "ESPAYOL"),   # «RCD ESPAYOL», errata de un título
         "FC Badalona": ("BADALONA",), "Granada": ("GRANADA",), "Madrid CFF": ("MADRID CFF",),
         "Real Madrid": ("REAL MADRID",), "Real Sociedad": ("REAL SOCIEDAD",), "Sevilla": ("SEVILLA",), "Tenerife": ("TENERIFE",),
         "Valencia": ("VALENCIA", "VCF"), "Levante": ("LEVANTE",), "Alhama": ("ALHAMA",)}


def _llano(s: str) -> str:
    s = "".join(c for c in unicodedata.normalize("NFD", str(s)) if unicodedata.category(c) != "Mn")
    return " " + re.sub(r"[^A-Z0-9]+", " ", s.upper()).strip() + " "


def _es(equipo: str, texto: str) -> bool:
    t = _llano(texto)
    return any(_llano(a).strip() in t for a in ALIAS.get(equipo, (equipo,)))


def load() -> dict:
    try:
        return json.loads(PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"subidas": [], "partidos": {}}


def casar(df: pd.DataFrame, subidas: list[dict]) -> dict:
    """{id del partido: vídeo} con los resúmenes que cuadran en marcador, fecha y equipos."""
    out = {}
    jug = df[df.played].copy()
    jug["date"] = pd.to_datetime(jug.date, utc=True)
    for v in subidas:
        m = TITULO.match(v["title"])
        if not m:
            continue
        hg, ag = int(m.group(2)), int(m.group(3))
        pub = pd.Timestamp(v["published"])
        pub = pub.tz_localize("UTC") if pub.tzinfo is None else pub
        q = jug[(jug.hg == hg) & (jug.ag == ag) & (jug.date <= pub + pd.Timedelta(hours=1)) & (jug.date >= pub - pd.Timedelta(days=4))]
        for x in q.itertuples():
            if _es(x.home, m.group(1)) and _es(x.away, m.group(4)):
                k = str(x.id)
                if k not in out or v["published"] < out[k]["published"]:      # la primera subida, no la resubida
                    out[k] = {"id": v["id"], "title": v["title"], "published": v["published"]}
    return out


def refresh(df: pd.DataFrame, verbose: bool = True) -> int:
    from . import videos
    D = load()
    have = {v["id"]: v for v in D.get("subidas", [])}
    desde = max([v["published"][:10] for v in have.values()] or [videos.INICIO])
    desde = min(desde, (pd.Timestamp(desde) - pd.Timedelta(days=3)).strftime("%Y-%m-%d")) if have else "2026-08-01"
    try:
        nuevas = videos._subidas(CANAL[0], desde, verbose)
    except Exception as ex:
        nuevas = []
        if verbose:
            print(f"  subidas del canal de Liga F: {ex}")
    n = 0
    for v in nuevas:
        if TITULO.match(v["title"]) and v["id"] not in have:
            have[v["id"]] = v
            n += 1
    D["subidas"] = sorted(have.values(), key=lambda v: v["published"])
    D["partidos"] = {**D.get("partidos", {}), **casar(df, D["subidas"])}
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(json.dumps(D, ensure_ascii=False, indent=0), encoding="utf-8")
    if verbose:
        print(f"[liga F] vídeos: {n} resúmenes nuevos; {len(D['partidos'])} partidos con su vídeo")
    return n
