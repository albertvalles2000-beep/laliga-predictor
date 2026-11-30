"""Resúmenes en vídeo oficiales de LaLiga (canales de YouTube de LALIGA EA SPORTS y LALIGA HYPERMOTION).

Se lee el feed RSS público de cada canal (los ~15 vídeos más recientes, sin clave ni rastreo de páginas) y se
guardan los que se titulan «LOCAL n - m VISITANTE | RESUMEN …» en data/videos.json. Como el refresco va cada
2 h, se recogen los resúmenes según salen; lo guardado no se borra. Si un partido no tiene su vídeo localizado,
el enlace lleva a la búsqueda de ese partido dentro del canal oficial (y se dice así).
"""
from __future__ import annotations

import html
import json
import re
import urllib.parse

import pandas as pd
import requests

from . import config
from .teams import canonical

PATH = config.ROOT / "data" / "videos.json"
UA = {"User-Agent": "laliga-predictor/0.1 (proyecto personal; panel de futbol)"}
CHANNELS = {1: ("UCTv-XvfzLX3i4IGWAm4sbmA", "LaLiga", "LALIGA EA SPORTS"),
            2: ("UCs3Gqvp1tO-nK-XNzFlopsg", "LALIGAHYPERMOTION", "LALIGA HYPERMOTION")}
TITLE = re.compile(r"^\s*(.+?)\s+(\d+)\s*-\s*(\d+)\s+(.+?)\s*\|\s*RESUMEN", re.I)


def load() -> list[dict]:
    try:
        return json.loads(PATH.read_text(encoding="utf-8"))
    except Exception:
        return []


def refresh(verbose: bool = False) -> int:
    """Añade los resúmenes nuevos de los dos canales. Devuelve cuántos ha añadido."""
    have = load()
    ids = {v["id"] for v in have}
    new = 0
    for liga, (cid, _, _) in CHANNELS.items():
        try:
            r = requests.get("https://www.youtube.com/feeds/videos.xml", params={"channel_id": cid}, headers=UA, timeout=20)
            r.raise_for_status()
        except Exception as ex:
            if verbose:
                print(f"  vídeos de la liga {liga}: {ex}")
            continue
        for ent in re.findall(r"<entry>(.*?)</entry>", r.text, re.S):
            vid = re.search(r"<yt:videoId>([^<]+)</yt:videoId>", ent)
            tit = re.search(r"<title>([^<]*)</title>", ent)
            pub = re.search(r"<published>([^<]+)</published>", ent)
            if not (vid and tit and pub) or vid.group(1) in ids:
                continue
            t = html.unescape(tit.group(1))
            m = TITLE.match(t)
            if not m:
                continue
            have.append({"id": vid.group(1), "liga": liga, "title": t, "published": pub.group(1),
                         "home": canonical(m.group(1).strip()), "away": canonical(m.group(4).strip()),
                         "hg": int(m.group(2)), "ag": int(m.group(3))})
            ids.add(vid.group(1))
            new += 1
    if new:
        PATH.parent.mkdir(parents=True, exist_ok=True)
        PATH.write_text(json.dumps(have, ensure_ascii=False, indent=1), encoding="utf-8")
    if verbose:
        print(f"  resúmenes en vídeo: {new} nuevos ({len(have)} guardados)")
    return new


def find(home: str, away: str, date, hg: int, ag: int) -> dict | None:
    """El resumen oficial de ese partido (mismos equipos y marcador, publicado en los 4 días siguientes)."""
    d = pd.Timestamp(date).tz_localize(None).normalize() if pd.Timestamp(date).tzinfo else pd.Timestamp(date).normalize()
    best = None
    for v in load():
        if v["home"] != home or v["away"] != away or (v["hg"], v["ag"]) != (int(hg), int(ag)):
            continue
        p = pd.Timestamp(v["published"]).tz_convert(None)
        if d - pd.Timedelta(days=1) <= p <= d + pd.Timedelta(days=5) and (best is None or v["published"] > best["published"]):
            best = v
    return best


def link(home: str, away: str, date, hg: int, ag: int, liga: int | None = None) -> tuple[str, bool]:
    """(url, es_el_vídeo_exacto). Si no está localizado, la búsqueda del partido en el canal oficial."""
    v = find(home, away, date, hg, ag)
    if v:
        return f"https://www.youtube.com/watch?v={v['id']}", True
    handle = CHANNELS.get(int(liga or config.LIGA), CHANNELS[1])[1]
    q = urllib.parse.quote(f"{home} {away} resumen")
    return f"https://www.youtube.com/@{handle}/search?query={q}", False
