"""Dónde verlo (c4, aprobado el 18/12/2026; la fuente es la prensa, como pidió el usuario).

El canal de cada partido sale de las guías «horario y dónde ver» que publican los periódicos (Marca, AS, Mundo Deportivo,
la prensa local), que ya recogemos en `news.json`. Se miran en cuanto salen, días antes del partido si las hay. Reglas:
- solo se enseña un canal si lo dan **dos medios distintos**; si no coinciden, no se pone nada;
- cuenta el canal que tiene el partido, no los diales donde se ve («DAZN LaLiga, dial 55 de Movistar Plus+» es DAZN):
  lo que va entre paréntesis no se lee;
- solo los artículos cuyo titular nombra a los dos equipos y no habla de otra competición (Copa, Champions…);
- de cada medio vale su artículo más reciente (si cambia el canal, manda lo último que dijo).
Se guarda en `data/[segunda/]tv.json`: los artículos leídos (para no volver a pedirlos) y el canal de cada partido.
"""
from __future__ import annotations

import json
import re

import pandas as pd

from . import config

PATH = config.DATA_DIR / "tv.json"

# título de guía de televisión
_GUIA = re.compile(r"(?i)d[oó]nde ver|c[oó]mo ver|\btv\b|televisi[oó]n|qu[eé] canal|\bcanal\b")
# otras competiciones: esas guías no valen para el partido de liga entre los mismos equipos
_OTRA = re.compile(r"(?i)copa|champions|europa league|conference|supercopa|amistoso|pretemporada|liga f\b|femenin")
# frases que hablan de dónde se emite
_FRASE = re.compile(r"(?i)\bver\b|televisi[oó]n|\bcanal|emiti|emisi[oó]n|retransmi|en directo|\btv\b")
# canal con el nombre que se enseña → cómo lo escribe la prensa
CANALES = [
    ("DAZN", r"\bDAZN\b"),
    ("M+ LaLiga", r"M\+\s?LaLiga|Movistar\s?(?:Plus\+?\s)?LaLiga|LaLiga por M\+"),
    ("M+ Vamos", r"M\+\s?Vamos|Vamos por M\+"),
    ("LaLiga TV Hypermotion", r"LaLiga\s?TV\s?Hypermotion|LaLiga\s?Hypermotion\s?TV"),
    ("GOL PLAY", r"\bGOL\s?PLAY\b"),
    ("La 1", r"\bLa 1\b"),
    ("Teledeporte", r"\bTeledeporte\b"),
    ("Aragón TV", r"Arag[oó]n TV"), ("TVG", r"\bTVG\b|Televisi[oó]n de Galicia"), ("À Punt", r"À\s?Punt"),
    ("Canal Sur", r"Canal Sur"), ("3Cat", r"\b3Cat\b|\bEsport3\b|\bTV3\b"), ("ETB", r"\bETB\s?\d?\b"),
    ("Telemadrid", r"Telemadrid"), ("TPA", r"\bTPA\b|\bRTPA\b"), ("Televisión Canaria", r"Televisi[oó]n Canaria"),
    ("7RM", r"\b7\s?RM\b|La 7 de Murcia"), ("CMM", r"\bCMM\b"), ("La 8", r"\bLa 8\b"), ("IB3", r"\bIB3\b"),
    ("Navarra TV", r"Navarra TV"),
]
_CRX = [(n, re.compile(rx)) for n, rx in CANALES]
_JOR = re.compile(r"(?i)jornada|horarios")


def frases_con_canal(texto: str) -> list[str]:
    """Las frases o líneas que nombran algún canal (para las guías de toda la jornada: «Sevilla - Racing: DAZN»)."""
    t = re.sub(r"\([^)]*\)", " ", texto or "")
    out = [f.strip()[:300] for f in re.split(r"(?<=[.!?])\s+|\n", t) if any(rx.search(f) for _, rx in _CRX)]
    return out[:80]


def canales_de(texto: str) -> list[str]:
    """Canales que nombra un artículo en las frases que hablan de dónde verlo (sin lo que va entre paréntesis)."""
    t = re.sub(r"\([^)]*\)", " ", texto or "")
    frases = [f for f in re.split(r"(?<=[.!?])\s+|\n", t) if _FRASE.search(f)]
    hay = set()
    for f in frases:
        f = re.sub(r"LaLiga TV Bar", " ", f)          # la señal para bares no es un canal de casa
        for n, rx in _CRX:
            if rx.search(f):
                hay.add(n)
    return [n for n, _ in CANALES if n in hay]


def _carga() -> dict:
    try:
        d = json.loads(PATH.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def actualiza(matches: pd.DataFrame, dias: int = 10, leer=None) -> dict:
    """Lee las guías de televisión de los partidos de los próximos `dias` y guarda el canal de los que tienen dos medios
    de acuerdo. `leer(url)` es `news.articulo` (se puede cambiar en las pruebas)."""
    from . import news
    leer = leer or news.articulo
    d = _carga()
    art, par = d.setdefault("art", {}), d.setdefault("partidos", {})
    hoy = pd.Timestamp.now().normalize()
    m = matches[(~matches.played.astype(bool)) & (matches.date >= hoy - pd.Timedelta(days=1))
                & (matches.date <= hoy + pd.Timedelta(days=dias))]
    nw = news.load()
    if m.empty or nw.empty:
        return d
    nw = nw.drop_duplicates("link")
    nw = nw[nw.title.fillna("").str.contains(_GUIA) & ~nw.title.fillna("").str.contains(_OTRA)]
    nw = nw.assign(_d=pd.to_datetime(nw.date, errors="coerce"))
    nw = nw[(nw._d >= hoy - pd.Timedelta(days=12))]

    def lee(x) -> dict:
        viejo = art.get(x.link)
        # se vuelve a leer solo si antes no se sacó el texto; si el medio rechazó la petición, no se insiste
        if viejo is None or (viejo.get("error") and "responde" not in viejo["error"] and "fuera de la lista" not in viejo["error"]):
            a = leer(x.link)
            txt = "" if a.get("error") else a.get("texto", "")
            art[x.link] = {"src": x.source, "fecha": x.date, "titulo": x.title, "canales": canales_de(txt),
                           "frases": frases_con_canal(txt), "error": a.get("error")}
        return art[x.link]

    for r in m.itertuples():
        ven = nw[(nw._d >= r.date - pd.Timedelta(days=12)) & (nw._d <= r.date + pd.Timedelta(days=1))]
        por_medio = {}
        for x in ven.sort_values("_d").itertuples():
            t = x.title or ""
            if news.nombra(r.home, t) and news.nombra(r.away, t):          # guía de este partido
                cs = lee(x)["canales"]
            elif _JOR.search(t):                                            # guía de toda la jornada: la frase de este partido
                fr = [f for f in lee(x).get("frases", []) if news.nombra(r.home, f) and news.nombra(r.away, f)]
                cs = canales_de(" ".join(fr)) if fr else []
            else:
                continue
            if cs:
                por_medio[x.source] = (cs, x.link)          # el más reciente de cada medio
        cuenta = {}
        for src, (cs, link) in por_medio.items():
            for c in cs:
                cuenta.setdefault(c, []).append([src, link])
        ok = [c for c, _ in CANALES if len(cuenta.get(c, [])) >= 2]
        if ok:
            par[r.match_id] = {"canales": ok, "fuentes": {c: cuenta[c] for c in ok},
                               "visto": pd.Timestamp.now().isoformat(timespec="minutes")}
        elif r.match_id in par and por_medio:
            par.pop(r.match_id)          # los medios ya no coinciden: mejor nada que un canal dudoso
    # se olvidan los artículos de hace más de 40 días
    corte = (hoy - pd.Timedelta(days=40)).isoformat()
    d["art"] = {k: v for k, v in art.items() if (v.get("fecha") or "") >= corte}
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return d


_CACHE: dict | None = None


def canales(match_id: str) -> list[str]:
    """Los canales con dos medios de acuerdo para este partido (vacío si no los hay)."""
    global _CACHE
    if _CACHE is None:
        _CACHE = _carga().get("partidos", {})
    return list((_CACHE.get(match_id) or {}).get("canales") or [])
