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
