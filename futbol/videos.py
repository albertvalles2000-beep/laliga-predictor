"""Resúmenes en vídeo oficiales de LaLiga (canales de YouTube de LALIGA EA SPORTS y LALIGA HYPERMOTION).

Se leen los feeds RSS públicos de YouTube, sin clave: el del canal (los ~15 vídeos más recientes) y el de cada lista
«RESÚMENES Jn | …» de la temporada, que trae los resúmenes de esa jornada (14/12/2026: antes solo se leía el canal y
los partidos de antes de que empezara a recogerse no tenían su vídeo). Las listas se buscan una vez al día en la página
de listas del canal. Se guardan los vídeos que se titulan «LOCAL n - m VISITANTE | RESUMEN …» en data/videos.json; lo
guardado no se borra. Cuando un partido tiene dos subidas, manda la que está en la lista de la jornada (la otra es una
resubida). Si un partido no tiene su vídeo localizado, el enlace lleva a la búsqueda del partido en el canal oficial.
"""
from __future__ import annotations

import html
import json
import re
import urllib.parse

import pandas as pd
import requests

from . import claves, config
from .teams import canonical

PATH = config.ROOT / "data" / "videos.json"
LISTAS = config.ROOT / "data" / "videos_listas.json"   # listas de resúmenes por jornada de cada canal
UA = {"User-Agent": "laliga-predictor/0.1 (proyecto personal; panel de futbol)"}
CHANNELS = {1: ("UCTv-XvfzLX3i4IGWAm4sbmA", "LaLiga", "LALIGA EA SPORTS"),
            2: ("UCs3Gqvp1tO-nK-XNzFlopsg", "LALIGAHYPERMOTION", "LALIGA HYPERMOTION")}
TITLE = re.compile(r"^\s*(.+?)\s+(\d+)\s*-\s*(\d+)\s+(.+?)\s*\|\s*RESUMEN", re.I)
# fuera los resúmenes de otras temporadas («ATLÉTICO DE MADRID 5-1 REAL BETIS 2015/16 | Resumen ampliado»)
VIEJO = re.compile(r"ampliado|\b(?:19|20)\d\d\s*/\s*\d\d\b", re.I)
LISTA = re.compile(r"RES[ÚU]MENES\s+J\s*(\d+)\b", re.I)
LISTA_VIEJA = re.compile(r"\b(?:19\d\d|20[01]\d|202[0-5])\s*/")      # «… 2025/26»: temporadas pasadas
POR_JORNADA = {1: 10, 2: 11}


def load() -> list[dict]:
    try:
        return json.loads(PATH.read_text(encoding="utf-8"))
    except Exception:
        return []


def _feed(params: dict) -> list[dict]:
    """Las entradas de un feed RSS de YouTube (canal o lista)."""
    r = requests.get("https://www.youtube.com/feeds/videos.xml", params=params, headers=UA, timeout=20)
    r.raise_for_status()
    out = []
    for ent in re.findall(r"<entry>(.*?)</entry>", r.text, re.S):
        vid = re.search(r"<yt:videoId>([^<]+)</yt:videoId>", ent)
        tit = re.search(r"<title>([^<]*)</title>", ent)
        pub = re.search(r"<published>([^<]+)</published>", ent)
        if vid and tit and pub:
            out.append({"id": vid.group(1), "title": html.unescape(tit.group(1)), "published": pub.group(1)})
    return out


def _listas(liga: int, handle: str, verbose: bool = False) -> dict:
    """Las listas «RESÚMENES Jn» de esta temporada del canal; la página de listas se mira como mucho una vez al día."""
    try:
        todo = json.loads(LISTAS.read_text(encoding="utf-8"))
    except Exception:
        todo = {}
    mias = {k: v for k, v in todo.items() if v.get("liga") == liga}
    hoy = pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d")
    if todo.get(f"_visto{liga}", {}).get("dia") == hoy:
        return mias
    try:
        r = requests.get(f"https://www.youtube.com/@{handle}/playlists", headers=UA, timeout=20)
        r.raise_for_status()
        t = r.text
        for pid in dict.fromkeys(re.findall(r'"contentId":"(PL[\w-]+)"', t)):
            i = t.find(f'"contentId":"{pid}"')
            m = re.search(r'"title":\{"content":"([^"]+)"', t[i:i + 6000])
            tt = html.unescape(m.group(1)) if m else ""
            j = LISTA.search(tt)
            if j and not LISTA_VIEJA.search(tt) and pid not in mias:
                mias[pid] = todo[pid] = {"liga": liga, "title": tt, "jornada": int(j.group(1)), "n": 0}
        todo[f"_visto{liga}"] = {"liga": 0, "dia": hoy}
        LISTAS.write_text(json.dumps(todo, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception as ex:
        if verbose:
            print(f"  listas de resúmenes de la liga {liga}: {ex}")
    return mias


API = "https://www.googleapis.com/youtube/v3/playlistItems"
INICIO = "2026-07-15"      # la temporada 2026-27: lo subido antes no interesa


def _subidas(cid: str, hasta: str, verbose: bool = False) -> list[dict]:
    """Los vídeos de la lista de subidas del canal (UU…) publicados desde `hasta`, con la API de datos de YouTube.

    17/12/2026: los feeds RSS solo traen los ~15 últimos vídeos y las listas por jornada no tienen todos los partidos.
    La clave la añade el proxy del entorno (secreto de red de www.googleapis.com, cabecera X-Goog-Api-Key): aquí no se
    lee ni se guarda. En el servidor propio, sin proxy, va en la variable YOUTUBE_API_KEY (futbol/claves.py). Cada página (50 vídeos) gasta 1 unidad de las 10.000 diarias. Sin clave, la API responde 403 y se
    sigue solo con los feeds."""
    out, tok = [], None
    for _ in range(80):                        # tope: 4.000 vídeos
        prm = {"part": "snippet", "playlistId": "UU" + cid[2:], "maxResults": 50}
        if tok:
            prm["pageToken"] = tok
        r = requests.get(API, params=prm, headers={**UA, **claves.cabecera("www.googleapis.com")}, timeout=20)
        if r.status_code in (400, 401, 403):
            if verbose:
                print(f"  API de YouTube no disponible ({r.status_code}): sigo con los feeds")
            return out
        r.raise_for_status()
        d = r.json()
        viejo = False
        for it in d.get("items", []):
            sn = it.get("snippet", {})
            pub = sn.get("publishedAt", "")
            vid = (sn.get("resourceId") or {}).get("videoId")
            if not vid or not pub:
                continue
            if pub[:10] < hasta:
                viejo = True
                continue
            out.append({"id": vid, "title": html.unescape(sn.get("title", "")), "published": pub})
        tok = d.get("nextPageToken")
        if viejo or not tok:
            break
    return out


def refresh(verbose: bool = False) -> int:
    """Añade los resúmenes nuevos de los dos canales y de sus listas por jornada. Devuelve cuántos ha añadido."""
    have = load()
    by_id = {v["id"]: v for v in have}
    new = 0

    def mete(ent, liga, en_lista):
        nonlocal new
        v = by_id.get(ent["id"])
        if v:
            if en_lista and not v.get("lista"):
                v["lista"] = True
                return True
            return False
        t = ent["title"]
        m = TITLE.match(t)
        if not m or VIEJO.search(t):
            return False
        v = {"id": ent["id"], "liga": liga, "title": t, "published": ent["published"],
             "home": canonical(m.group(1).strip()), "away": canonical(m.group(4).strip()),
             "hg": int(m.group(2)), "ag": int(m.group(3))}
        if en_lista:
            v["lista"] = True
        have.append(v)
        by_id[v["id"]] = v
        new += 1
        return True

    cambio = False
    for liga, (cid, handle, _) in CHANNELS.items():
        try:
            for ent in _feed({"channel_id": cid}):
                cambio |= mete(ent, liga, False)
        except Exception as ex:
            if verbose:
                print(f"  vídeos de la liga {liga}: {ex}")
        listas = _listas(liga, handle, verbose)
        hechas = False
        for pid, info in listas.items():
            if info.get("n", 0) >= POR_JORNADA[liga]:
                continue                       # lista completa: ya están todos sus partidos
            try:
                ents = _feed({"playlist_id": pid})
            except Exception as ex:
                if verbose:
                    print(f"  lista {info.get('title')}: {ex}")
                continue
            for ent in ents:
                cambio |= mete(ent, liga, True)
            if ents and not any(TITLE.match(x["title"]) for x in ents):
                info["n"] = 99                 # lista mal titulada que no trae resúmenes: no se vuelve a leer
                hechas = True
                continue
            info["n"] = len({(by_id[x["id"]]["home"], by_id[x["id"]]["away"]) for x in ents if x["id"] in by_id})
            hechas = True
        if hechas:
            try:
                todo = json.loads(LISTAS.read_text(encoding="utf-8"))
            except Exception:
                todo = {}
            todo.update(listas)
            LISTAS.write_text(json.dumps(todo, ensure_ascii=False, indent=1), encoding="utf-8")
    # la lista de subidas completa con la API (si hay clave): la primera vez desde el inicio de la temporada, luego
    # desde dos días antes del último repaso (por si se publicó tarde)
    try:
        todo = json.loads(LISTAS.read_text(encoding="utf-8"))
    except Exception:
        todo = {}
    hoy = pd.Timestamp.now(tz="UTC")
    marca = False
    for liga, (cid, handle, _) in CHANNELS.items():
        k = f"_api{liga}"
        desde = todo.get(k, {}).get("desde")
        desde = (pd.Timestamp(desde) - pd.Timedelta(days=2)).strftime("%Y-%m-%d") if desde else INICIO
        try:
            ents = _subidas(cid, desde, verbose)
        except Exception as ex:
            if verbose:
                print(f"  API de YouTube, liga {liga}: {ex}")
            continue
        if not ents:
            continue
        for ent in ents:
            cambio |= mete(ent, liga, False)
        todo[k] = {"liga": 0, "desde": hoy.strftime("%Y-%m-%d")}
        marca = True
    if marca:
        LISTAS.write_text(json.dumps(todo, ensure_ascii=False, indent=1), encoding="utf-8")
    # fuera los resúmenes de otras temporadas que se colaron antes del filtro
    viejos = [v for v in have if VIEJO.search(v["title"])]
    for v in viejos:
        have.remove(v)
    if cambio or viejos:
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
        # si hay dos subidas, la de la lista de la jornada; si no, la primera (la otra suele ser una resubida)
        if d - pd.Timedelta(days=1) <= p <= d + pd.Timedelta(days=5) and (
                best is None or (bool(v.get("lista")), best["published"]) > (bool(best.get("lista")), v["published"])):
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
