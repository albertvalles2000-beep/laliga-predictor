"""Partidos de cada equipo en todas las competiciones (Liga, Copa del Rey, Supercopa y Europa) en la temporada en
curso, desde los calendarios públicos de ESPN (los mismos que ya usa context.py, con su caché). Sirve para la ficha de
partido: ver lo que ha hecho un equipo también en Copa y en Europa, en casa o fuera."""
from __future__ import annotations

import pandas as pd

from . import config
from .context import ESPN, _get
from .teams import canonical

LIGAS = ("esp.1", "esp.2")
COMP = [("Copa del Rey", "Copa"), ("Supercopa", "Supercopa"), ("Champions", "Champions"), ("Europa League", "Europa League"),
        ("Conference", "Conference"), ("Super Cup", "Supercopa de Europa"), ("Club World", "Mundial de Clubes"),
        ("LALIGA 2", "Liga"), ("LaLiga 2", "Liga"), ("Segunda", "Liga"), ("LALIGA", "Liga"), ("LaLiga", "Liga")]
_IDS: dict | None = None
_CACHE: dict = {}


def _season_start() -> int:
    t = pd.Timestamp.today()
    return t.year if t.month >= 7 else t.year - 1


def ids() -> dict[str, str]:
    """Equipo (nombre del laboratorio) → id de ESPN, de los calendarios de Primera y Segunda de la temporada."""
    global _IDS
    if _IDS is not None:
        return _IDS
    y = _season_start()
    out = {}
    for lg in LIGAS:
        for yy in (y, y + 1):
            d = _get(f"{ESPN}/{lg}/scoreboard?dates={yy}&limit=1000", f"espn_sb_{lg}_{yy}.json", 86400)
            for ev in (d or {}).get("events", []):
                if pd.Timestamp(ev["date"]).tz_convert(None) < pd.Timestamp(f"{y}-07-01"):
                    continue
                for c in ev["competitions"][0]["competitors"]:
                    out[canonical(c["team"]["displayName"])] = c["team"]["id"]
    _IDS = out
    return out


def _comp(name: str) -> str | None:
    for k, v in COMP:
        if k.lower() in (name or "").lower():
            return v
    return None


def partidos(team: str) -> pd.DataFrame:
    """Partidos terminados de la temporada en curso, en todas las competiciones oficiales."""
    if team in _CACHE:
        return _CACHE[team]
    tid = ids().get(team)
    rows = []
    if tid:
        y = _season_start()
        d = _get(f"{ESPN}/all/teams/{tid}/schedule?season={y}", f"espn_sched_{tid}_{y}.json", 6 * 3600, pause=0.2)
        for ev in (d or {}).get("events", []):
            comp = ev["competitions"][0]
            if not ((comp.get("status") or {}).get("type") or {}).get("completed"):
                continue
            lg = (ev.get("league") or {}).get("name") or (ev.get("league") or {}).get("abbreviation") or ""
            c = _comp(lg)
            me = [x for x in comp["competitors"] if x["team"]["id"] == tid]
            op = [x for x in comp["competitors"] if x["team"]["id"] != tid]
            if not c or not me or not op:
                continue
            sc = lambda x, k="value": (x.get("score") or {}).get(k) if isinstance(x.get("score"), dict) else x.get("score")
            try:
                gf, ga = int(float(sc(me[0]))), int(float(sc(op[0])))
            except (TypeError, ValueError):
                continue
            pf, pa = sc(me[0], "shootoutScore"), sc(op[0], "shootoutScore")
            rows.append({"date": pd.Timestamp(ev["date"]).tz_convert("Europe/Madrid").tz_localize(None), "comp": c,
                         "home": me[0].get("homeAway") == "home", "rival": canonical(op[0]["team"]["displayName"]),
                         "gf": gf, "ga": ga, "pf": int(pf) if pf is not None else None, "pa": int(pa) if pa is not None else None})
    df = pd.DataFrame(rows, columns=["date", "comp", "home", "rival", "gf", "ga", "pf", "pa"])
    _CACHE[team] = df.sort_values("date").reset_index(drop=True)
    return _CACHE[team]
