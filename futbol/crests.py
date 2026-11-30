"""Escudos oficiales (ESPN) incrustados como data URI, para el panel. Se descargan una vez y se guardan."""
from __future__ import annotations

import base64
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
    if not src:
        ini = "".join(w[0] for w in team.split()[:2]).upper()
        return f'<span class="{cls} cr-x" style="width:{size}px;height:{size}px">{ini}</span>'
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
