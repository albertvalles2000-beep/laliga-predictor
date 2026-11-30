"""Lista oficial de la quiniela y sus resultados, jornada a jornada.

La web de Loterías y Apuestas del Estado bloquea el acceso automatizado, así que se lee de una web pública que
reproduce el boleto oficial y el escrutinio (combinacionganadora.com), con un User-Agent identificado y una sola
petición por actualización. Si un día no responde, el panel sigue con lo guardado.
"""
from __future__ import annotations

import html
import json
import re
import urllib.request

from . import config

URL = "https://www.combinacionganadora.com/quiniela/resultados/"
OUT = config.ROOT / "data" / "quiniela_oficial.json"
MESES = {m: i for i, m in enumerate(["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                                      "septiembre", "octubre", "noviembre", "diciembre"], 1)}
ALIAS = {"Racing De Santander": "Racing", "Racing de Santander": "Racing", "Sporting de Gijón": "Sporting Gijón", "Betis": "Real Betis",
         "Celta": "Celta de Vigo", "Athletic": "Athletic Club", "Ath. Bilbao": "Athletic Club", "At. Madrid": "Atlético de Madrid",
         "R. Sociedad": "Real Sociedad", "R. Madrid": "Real Madrid", "R. Oviedo": "Real Oviedo", "Oviedo": "Real Oviedo",
         "Deportivo de La Coruña": "Deportivo", "Dep. Coruña": "Deportivo", "Valladolid": "Valladolid", "Rayo": "Rayo Vallecano"}


def _lines(text: str) -> list[str]:
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", text, flags=re.S)
    t = html.unescape(re.sub(r"<[^>]+>", "\n", t))
    return [l.strip() for l in t.splitlines() if l.strip()]


def _team(name: str) -> str:
    """Solo se normalizan los equipos de Primera y Segunda con nombre inequívoco; el resto (selecciones,
    europeos, femeninos) se deja tal cual."""
    from . import crests
    if name in ALIAS:
        return ALIAS[name]
    return name if name in crests.load() else name


def parse(text: str) -> list[dict]:
    L = _lines(text)
    out, i = [], 0
    date_re = re.compile(r"^(Lunes|Martes|Miércoles|Jueves|Viernes|Sábado|Domingo), (\d{1,2}) (\w+) (\d{4})$")
    while i < len(L):
        m = date_re.match(L[i])
        if not m:
            i += 1
            continue
        fecha = f"{int(m.group(4)):04d}-{MESES.get(m.group(3).lower(), 0):02d}-{int(m.group(2)):02d}"
        j, partidos = i + 1, []
        while j < len(L) and len(partidos) < 15 and not date_re.match(L[j]):
            if L[j].isdigit() and int(L[j]) == len(partidos) + 1 and j + 3 < len(L) and L[j + 2] == "-":
                loc, vis = L[j + 1], L[j + 3]
                gl = gv = None
                k = j + 4
                if k + 1 < len(L) and re.fullmatch(r"\d+", L[k]) and re.fullmatch(r"-\d+", L[k + 1]):
                    gl, gv = int(L[k]), int(L[k + 1][1:])
                    k += 2
                fin = k < len(L) and L[k].startswith("Fin")
                partidos.append({"n": len(partidos) + 1, "local": _team(loc), "visitante": _team(vis),
                                 "goles": [gl, gv] if gl is not None else None, "final": bool(fin)})
                j = k
            else:
                j += 1
        if len(partidos) == 15:
            out.append({"fecha": fecha, "partidos": partidos})
        i = j
    return out


def fetch(verbose: bool = True) -> list[dict]:
    """Descarga y guarda las jornadas (se fusionan con las ya guardadas)."""
    saved = load()
    try:
        req = urllib.request.Request(URL, headers={"User-Agent": "laliga-predictor (uso personal; panel de la quiniela)"})
        text = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
        new = parse(text)
    except Exception as ex:
        if verbose:
            print(f"[quiniela] no se pudo leer la lista oficial: {ex}")
        return list(saved.values())
    for j in new:
        saved[j["fecha"]] = j
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(saved, ensure_ascii=False, indent=1))
    if verbose:
        print(f"[quiniela] {len(new)} jornadas leídas ({len(saved)} guardadas)")
    return sorted(saved.values(), key=lambda j: j["fecha"])


def load() -> dict:
    return json.loads(OUT.read_text()) if OUT.exists() else {}
