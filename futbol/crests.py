"""Escudos oficiales (ESPN) incrustados como data URI, para el panel. Se descargan una vez y se guardan."""
from __future__ import annotations

import base64
import re
import io
import json
import urllib.request

from . import config
from .teams import canonical

PATH = config.ROOT / "data" / "crests.json"
LEAGUES = ("esp.1", "esp.2")
_C: dict | None = None


def refresh(verbose: bool = True) -> int:
    from PIL import Image
    out = load()
    for lg in LEAGUES:
        u = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{lg}/teams"
        d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "laliga-predictor"}), timeout=30))
        for t in d["sports"][0]["leagues"][0]["teams"]:
            t = t["team"]
            name = canonical(t["displayName"])
            logos = t.get("logos") or []
            if not logos or name in out:
                continue
            try:
                raw = urllib.request.urlopen(urllib.request.Request(logos[0]["href"], headers={"User-Agent": "laliga-predictor"}), timeout=30).read()
                im = Image.open(io.BytesIO(raw)).convert("RGBA")
                im.thumbnail((96, 96))
                b = io.BytesIO()
                im.save(b, "PNG", optimize=True)
                out[name] = "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()
            except Exception as ex:
                if verbose:
                    print(f"[escudos] {name}: {ex}")
    PATH.write_text(json.dumps(out))
    global _C
    _C = out
    if verbose:
        print(f"[escudos] {len(out)} equipos")
    return len(out)


def load() -> dict:
    global _C
    if _C is None:
        _C = json.loads(PATH.read_text()) if PATH.exists() else {}
    return _C


def img(team: str, size: int = 24, cls: str = "cr") -> str:
    src = load().get(team)
    if not src:   # equipos modestos sin escudo en las fuentes: escudo genérico con iniciales
        words = [w for w in re.sub(r"^(CD|CF|UD|SD|RC|CD\.)\s+", "", team).split() if w[0].isalpha()]
        ini = "".join(w[0] for w in words[:2]).upper() or team[:2].upper()
        return (f'<svg class="{cls}" width="{size}" height="{size}" viewBox="0 0 32 34" aria-hidden="true">'
                f'<path d="M16 2 L29 6 V16 C29 24 23 29 16 31 C9 29 3 24 3 16 V6 Z" fill="#1b3550" stroke="#0f1e2e" stroke-width="1"/>'
                f'<text x="16" y="20" text-anchor="middle" font-family="Roboto Condensed, Arial" font-weight="700" font-size="11" fill="#fff">{ini}</text></svg>')
    return f'<img class="{cls}" src="{src}" width="{size}" height="{size}" alt="">'


_COL: dict = {}
# color de la equipación (gradas del campo del local); si falta, se deduce del escudo
KIT = {"Real Madrid": "#e9e9e6", "Barcelona": "#a50044", "Atlético de Madrid": "#cb3524", "Athletic Club": "#ee2523",
       "Real Sociedad": "#0067b1", "Real Betis": "#0bb363", "Villarreal": "#ffe667", "Sevilla": "#e9e9e6", "Valencia": "#e9e9e6",
       "Celta de Vigo": "#8ac3ee", "Osasuna": "#c8102e", "Getafe": "#005999", "Espanyol": "#007fc8", "Rayo Vallecano": "#e9e9e6",
       "Mallorca": "#c8102e", "Alavés": "#005aa7", "Girona": "#d4202c", "Las Palmas": "#ffe400", "Leganés": "#0a4da2",
       "Valladolid": "#5d2a83", "Deportivo": "#1d5fae", "Racing": "#e9e9e6", "Levante": "#003e7e", "Elche": "#e9e9e6",
       "Málaga": "#0b6fb8", "Real Oviedo": "#0054a6", "Sporting Gijón": "#d71920", "Almería": "#d71920", "Cádiz": "#ffe100",
       "Granada": "#c8102e", "Eibar": "#a50044", "Burgos": "#e9e9e6", "Albacete": "#e9e9e6", "Tenerife": "#e9e9e6",
       "Córdoba": "#0b7a3e", "Castellón": "#e9e9e6", "Huesca": "#a50044", "Zaragoza": "#e9e9e6", "Mirandés": "#d71920",
       "Eldense": "#0b4f9c", "Andorra": "#004b93", "Sabadell": "#0067b1", "Ceuta": "#e9e9e6", "Cultural Leonesa": "#e9e9e6",
       "Celta B": "#8ac3ee", "Real Sociedad B": "#0067b1", "Racing Ferrol": "#0b5c9e", "Villarreal B": "#ffe667"}


def color(team: str, default: str = "#1b3550") -> str:
    """Color principal del escudo (el más frecuente que no sea blanco, negro ni transparente)."""
    if team in KIT:
        return KIT[team]
    if team in _COL:
        return _COL[team]
    src = load().get(team)
    out = default
    if src:
        try:
            from PIL import Image
            im = Image.open(io.BytesIO(base64.b64decode(src.split(",", 1)[1]))).convert("RGBA").resize((48, 48))
            cnt = {}
            for r, g, b, a in im.getdata():
                if a < 200:
                    continue
                mx, mn = max(r, g, b), min(r, g, b)
                if mx > 225 and mn > 200 or mx < 40 or (mx - mn) < 40:      # blanco, negro o gris
                    continue
                k = (r // 24 * 24, g // 24 * 24, b // 24 * 24)
                cnt[k] = cnt.get(k, 0) + 1
            if cnt:
                r, g, b = max(cnt, key=cnt.get)
                out = f"#{r:02x}{g:02x}{b:02x}"
        except Exception:
            pass
    _COL[team] = out
    return out


# ----------------------------------------------------------------------------
# Escudos de equipos de fuera de LaLiga (quiniela: europeos, femeninos, selecciones)
# ----------------------------------------------------------------------------
MEN = ["esp.1", "esp.2", "esp.copa_del_rey", "esp.3", "aut.1", "cyp.1", "nor.1", "ukr.1", "aze.1", "gre.1", "sui.1", "cze.1", "rou.1", "eng.1", "eng.2", "ita.1", "ger.1", "fra.1", "por.1", "ned.1", "bel.1", "tur.1",
       "sco.1", "uefa.champions", "uefa.europa", "uefa.europa.conf"]
WOMEN = ["esp.w.1", "uefa.wchampions", "eng.w.1"]
NATIONS = ["fifa.worldq.uefa", "uefa.nations"]
ALIAS_X = {"nápoles": "napoli", "milan": "ac milan", "bayern m.": "bayern münchen", "b. dortmund": "borussia dortmund",
           "brujas": "club brugge", "manch. united": "manchester united", "psg": "paris saint-germain", "paris sg": "paris saint-germain",
           "inter de milán": "internazionale", "ol lyonnes": "lyon", "s. praga": "slavia prague", "slavia praga": "slavia prague",
           "sl. bratislava": "slovan bratislava", "r. unión sg": "union st.-gilloise", "lille losc": "lille", "plzen": "viktoria plzen",
           "aek atenas": "aek athens", "bodoglimt": "bodo/glimt", "csu craiova": "universitatea craiova", "lask linz": "lask",
           "leipzig": "rb leipzig", "sporting": "sporting cp", "hacken": "bk häcken", "austria viena": "austria vienna",
           "leuven": "oh leuven", "real madrid cf": "real madrid", "atlético madrid": "atlético de madrid", "athletic de bilbao": "athletic club",
           "r. zaragoza": "zaragoza", "r. sociedad b": "real sociedad b", "cd. castellón": "castellón", "fc andorra": "andorra",
           "bosnia-herzegovina": "bosnia y herzegovina", "rep. irlanda": "república de irlanda", "repub. checa": "chequia",
           "s. marino": "san marino", "celta fortuna": "celta", "chelsea": "chelsea", "bournemouth": "afc bournemouth",
           "brighton": "brighton & hove albion", "logroño": "dux logroño", "badalona": "badalona women", "roma": "as roma"}


def _norm(n: str) -> str:
    import unicodedata
    n = unicodedata.normalize("NFKD", n.lower()).encode("ascii", "ignore").decode()
    for w in (" femenino", " fem", " women", " w"):
        n = n.replace(w, "")
    n = re.sub(r"\b(fc|cf|cd|sd|ud|afc|sc|club|de futbol)\b\.?", " ", n)
    return re.sub(r"\s+", " ", n).strip(" .")


def _women(name: str) -> bool:
    return bool(re.search(r"(Femenino|FEM\b| F$|Women|Madrid CFF)", name))


def extend(names: list[str], verbose: bool = True) -> int:
    """Busca y guarda escudos para nombres que aún no tienen (fuzzy sobre listas de equipos de ESPN)."""
    import difflib
    from PIL import Image
    have = load()
    todo = [n for n in names if n not in have]
    if not todo:
        return 0
    pools = {}
    for kind, lgs in (("men", MEN), ("women", WOMEN), ("nat", NATIONS)):
        idx = {}
        for lg in lgs:
            u = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{lg}/teams?limit=500&lang=es&region=es"
            try:
                d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "laliga-predictor"}), timeout=30))
                for t in d["sports"][0]["leagues"][0]["teams"]:
                    t = t["team"]
                    if t.get("logos"):
                        idx.setdefault(_norm(t["displayName"]), t["logos"][0]["href"])
            except Exception:
                continue
        pools[kind] = idx
    added = 0
    for n in todo:
        base = re.sub(r"\s+(Femenino|FEM|F)$", "", n).strip()
        key = ALIAS_X.get(base.lower(), base)
        nk = _norm(key)
        order = (["women", "nat"] if _women(n) else ["men", "nat"])
        url = None
        cands_k = [nk, _norm(base)]
        for kind in order:
            pool = pools.get(kind, {})
            for k_ in cands_k:
                if k_ in pool:
                    url = pool[k_]
                    break
                sub = [p_ for p_ in pool if re.search(rf"\b{re.escape(k_)}\b", p_) or (len(p_) > 3 and re.search(rf"\b{re.escape(p_)}\b", k_))]
                if len(sub) == 1:
                    url = pool[sub[0]]
                    break
                c = difflib.get_close_matches(k_, list(pool), n=1, cutoff=0.82)
                if c:
                    url = pool[c[0]]
                    break
            if url:
                break
        if not url and _women(n):   # el femenino de un club: su escudo de club
            pool = pools.get("men", {})
            c = difflib.get_close_matches(nk, list(pool), n=1, cutoff=0.82)
            url = pool[c[0]] if c else None
        if not url:
            if verbose:
                print(f"[escudos] sin escudo: {n}")
            continue
        try:
            raw = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "laliga-predictor"}), timeout=30).read()
            im = Image.open(io.BytesIO(raw)).convert("RGBA")
            im.thumbnail((64, 64))
            b = io.BytesIO()
            im.save(b, "PNG", optimize=True)
            have[n] = "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()
            added += 1
        except Exception:
            continue
    PATH.write_text(json.dumps(have))
    if verbose:
        print(f"[escudos] {added} añadidos")
    return added
